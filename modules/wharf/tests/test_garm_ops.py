"""CI meter/desk regressions, entirely on saved inventories and the byte-stream GARM API."""
import contextlib
import copy
import datetime as dt
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import test_garm as fixtures
from test_garm import StubGarm, fixture, load, MOD


class Operations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.Garm.setUpClass()
        cls.c = fixtures.Garm.cp
        cls.m = cls.c.garm_meter
        import garm_desk
        cls.d = garm_desk
        cls.collect = staticmethod(garm_desk.collect)   # the real one; setUp stubs it for every desk tick
        burst_path = MOD.parent / "lighthouse/lib/burst.py"
        cls.b = load("meter_bill", burst_path)

    @classmethod
    def tearDownClass(cls):
        fixtures.Garm.tearDownClass()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.t = Path(self.temp.name)
        self.doc = fixture()
        self.doc["money"] = {"ceiling_usd_month": 100, "priced": "2026-12-01", "host": "fixed-host", "armed": True,
                             "yard": "ci-desk", "state_dir": str(self.t), "infrastructure_projects": ["images"],
                             "floor_state": str(self.t / "floor.json"),
                             "usd_hour": {"disk_gb": .0001, "image_gb": .00005, "address": {"demand": .005, "spot": .0025},
                                          "n4a-standard-2": {"demand": .08, "spot": .025}}}
        self.path = self.t / "pools.json"
        self.path.write_text(json.dumps(self.doc))
        self.now = self.m.epoch("2026-12-15T12:00:00Z")
        stub = patch.object(self.d, "collect", return_value=None)
        stub.start()
        self.addCleanup(stub.stop)
        ref = patch.object(self.c, "garm_main_ref", return_value="origin/main")   # no fetch
        ref.start()
        self.addCleanup(ref.stop)

    def test_month_slices_and_carry(self):
        start = self.m.epoch("2026-12-01T00:00:00Z")
        ledger = []
        for day in range(31):
            now = start + day * 86400
            limit = self.m.allowance(self.b, ledger, 100, now)
            self.assertAlmostEqual(limit, 100 * (day + 1) / 31)
            ledger.append({"from": now, "seconds": 86400, "at": now + 86400, "usd": 100 / 31})
        self.assertAlmostEqual(self.b.month_spend(ledger, start), 100)
        self.assertAlmostEqual(self.m.allowance(self.b, [], 100, start + 86400), 100 / 30)
        jan = self.m.epoch("2027-01-01T00:00:00Z")
        self.assertAlmostEqual(self.m.allowance(self.b, ledger, 100, jan), 100 / 31)

    def test_lifetime_cursor_no_double_charge_or_lost_tail(self):
        start = self.now - 3600
        resource = {"project/vm/1": {"name": "project/vm/1", "status": "RUNNING", "last_start": start, "last_stop": None, "usd_per_hour": 1}}
        state = self.m.account(self.b, {}, resource, self.now, "2026-12-01")
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], self.now), 1)
        self.assertEqual(state, self.m.account(self.b, state, resource, self.now, "2026-12-01"))
        state = self.m.account(self.b, state, {}, self.now + 60, "2026-12-01")
        total = self.b.month_spend(state["ledger"], self.now)
        state = self.m.account(self.b, state, {}, self.now + 120, "2026-12-01")
        self.assertAlmostEqual(total, 1 + 1 / 60, places=6)
        self.assertEqual(total, self.b.month_spend(state["ledger"], self.now))
        closed = {"project/vm/2": dict(resource["project/vm/1"], name="project/vm/2", status="TERMINATED", last_stop=start + 600)}
        state = self.m.account(self.b, {}, closed, self.now, "2026-12-01")
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], self.now), 1 / 6, places=6)
        late = self.m.account(self.b, {"prev": {"at": self.now}}, closed, self.now + 60, "2026-12-01")
        self.assertAlmostEqual(self.b.month_spend(late["ledger"], self.now), 1 / 6, places=6)

    def test_storage_builder_and_spot_are_priced(self):
        def cloud(project, kind):
            base = {"id": "1", "name": "rent-a-one", "creationTimestamp": "2026-12-15T11:00:00Z"}
            return [dict(base, machineType="types/n4a-standard-2", status="RUNNING", scheduling={"provisioningModel": "SPOT"},
                         networkInterfaces=[{"accessConfigs": [{"natIP": "192.0.2.1"}]}])] if kind == "instances" else [dict(base, sizeGb="50", diskSizeGb="25")]
        with patch.object(self.m, "cloud", cloud), patch.object(self.m.subprocess, "run", return_value=Mock(returncode=0, stdout="[]")):
            rows, vms = self.m.inventory(self.doc, self.now)
        self.assertEqual(len(vms), 2)
        self.assertEqual(rows["proj-a/vm/1"]["usd_per_hour"], .025)
        self.assertEqual(rows["images/images/1"]["usd_per_hour"], .00125)
        self.assertIn("images/disks/1", rows)
        self.doc["money"]["infrastructure_projects"] = ["proj-a"]
        with self.assertRaises(ValueError):
            self.m.money(self.doc)

    def qkey(self, labels, kind="queue"):
        return kind + ":" + ",".join(sorted(str(x).lower() for x in labels))

    def stub_pools(self):
        stub = StubGarm()
        for p in self.c.garm.plan(self.doc, [], {"id": "repo-1"}, stub.controller):
            if p["verb"] == "create":
                stub.pools["pool-" + p["name"]] = dict(p["params"], id="pool-" + p["name"])
        return stub

    def test_ceiling_mid_job_closes_rent_keeps_busy_and_fixed(self):
        stub = self.stub_pools()
        rent = stub.pools["pool-rent-a"]
        stub.instances[rent["id"]] = [{"id": "i1", "name": "rent-a-busy"}, {"id": "i2", "name": "rent-a-idle"}]
        runners = [{"name": "rent-a-busy", "status": "online", "busy": True}, {"name": "rent-a-idle", "status": "online", "busy": False}]
        api = Mock()
        api.instances.side_effect = lambda pid: stub.instances.get(pid, [])
        receipt = {"at": self.now, "ledger": [], "resources": {}, "prev": {"at": self.now}}
        with patch.object(self.m, "service"), patch.object(self.m.time, "time", return_value=self.now), \
                patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "account", return_value=receipt), patch.object(self.m, "allowance", return_value=0), \
                patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.c, "runners_of", return_value=(runners, None)), patch.object(self.c, "garm_plan", side_effect=self.shuts_rent_a) as apply, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 0)
        written = json.loads(self.path.read_text())
        self.assertFalse(written["pools"][-1]["enabled"])
        self.assertNotIn("enabled", written["pools"][0])
        api.call.assert_called_once_with("DELETE", "/instances/rent-a-idle")
        self.assertEqual(apply.call_args.kwargs["budget"], "close")
        self.assertEqual(self.m.read(self.t / "meter.json")["complete_at"], self.now)

    def test_incomplete_closure_still_deletes_idle_and_stays_incomplete(self):
        stub = self.stub_pools()
        stub.instances["pool-rent-a"] = [{"id": "i2", "name": "rent-a-idle"}]
        runners = [{"name": "rent-a-idle", "status": "online", "busy": False}]
        api = Mock()
        api.instances.side_effect = lambda pid: stub.instances.get(pid, [])
        receipt = {"at": self.now, "complete_at": self.now - 60, "ledger": [], "resources": {}, "prev": {"at": self.now}}
        with patch.object(self.m, "service"), patch.object(self.m.time, "time", return_value=self.now), \
                patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "account", return_value=receipt), patch.object(self.m, "allowance", return_value=0), \
                patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.c, "runners_of", return_value=(runners, None)), \
                patch.object(self.c, "garm_plan", side_effect=self.c.Refusal("rent still enabled after the closure: rent-a (dup)")), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 3)
        self.assertEqual([x.args for x in api.call.call_args_list if x.args[0] != "GET"], [("DELETE", "/instances/rent-a-idle")])
        saved = self.m.read(self.t / "meter.json")
        self.assertEqual(saved["complete_at"], self.now - 60)
        self.assertIn("rent closure incomplete", saved["error"])
        self.assertIn("rent closure incomplete", out.getvalue())

    def test_unread_meter_closes_rent_and_preserves_ledger(self):
        state = {"at": self.now - 600, "ledger": [{"usd": 10}]}
        self.m.save(self.t / "meter.json", state)
        with patch.object(self.m, "service"), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "inventory", side_effect=ValueError("cloud unread")), \
                patch.object(self.c, "garm_plan", side_effect=self.shuts_rent_a), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 3)
        self.assertFalse(json.loads(self.path.read_text())["pools"][-1]["enabled"])
        self.assertEqual(self.m.read(self.t / "meter.json"), dict(
            state, closed=True, error="ValueError: cloud unread", meter_closed=["rent-a"]))   # no complete_at

    @staticmethod
    def shuts_rent_a(*args, on_closed=None, **kwargs):
        """garm_plan's closure, GARM's rent-a disabled by it."""
        on_closed("rent-a")

    def test_garm_unread_still_tries_the_closure_and_marks_no_row(self):
        with patch.object(self.m, "service"), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "inventory", return_value=({}, [])), \
                patch.object(self.c, "garm_api", side_effect=self.c.Unreadable("GARM unread")), \
                patch.object(self.c, "garm_plan", side_effect=self.c.Unreadable("GARM unread")) as apply, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 3)
        self.assertEqual(self.m.read(self.path), self.doc)   # nothing closed, so nothing for the meter to reopen
        self.assertEqual(apply.call_args.kwargs["budget"], "close")

    def test_session_refused_before_live_reads(self):
        with patch.object(self.c.common, "unattended_caller", return_value="a session"), patch.object(self.m, "inventory") as cloud:
            with self.assertRaises(self.c.Refusal):
                self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json")
        cloud.assert_not_called()

    def test_failed_apply_keeps_completion_stale_even_after_a_bill(self):
        stub = self.stub_pools()
        receipt = {"at": self.now, "complete_at": self.now - 301, "ledger": [], "resources": {}, "prev": {"at": self.now}}
        api = Mock()
        api.instances.return_value = []
        with patch.object(self.m, "service"), patch.object(self.m.time, "time", return_value=self.now), \
                patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "account", return_value=receipt), patch.object(self.c, "garm_api", return_value=api), \
                patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.c, "runners_of", return_value=([], None)), patch.object(self.c, "garm_plan", side_effect=self.c.Refusal("apply failed")):
            with self.assertRaises(self.c.Refusal):
                self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json")
        self.assertEqual(self.m.read(self.t / "meter.json")["complete_at"], self.now - 301)

    def test_budget_apply_only_toggles_enabled_even_with_pending_tags(self):
        stub = self.stub_pools()
        self.doc["pools"][-1].update(enabled=False, tags=["changed"])
        with patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), \
                patch.object(self.c, "garm_api", return_value=self.c.garm.Api(stub.url, "stub-jwt")), \
                patch.object(self.c.common, "unattended_caller", return_value=None), \
                patch.object(self.c, "garm_refusals", side_effect=AssertionError("closure must not read routing")), contextlib.redirect_stdout(io.StringIO()):
            self.c.garm_plan(".", self.doc, self.doc["repository"], write=True, budget="close")
        self.assertEqual(stub.writes[-1][2], {"enabled": False})

    def test_every_page_and_partial_snapshot_suppresses_all_alarms(self):
        rs = [{"id": i + 1, "name": "runner-%d" % i} for i in range(130)]
        with patch.object(self.c, "gh_read", side_effect=[(True, {"runners": rs[:100], "total_count": 130}), (True, {"runners": rs[100:], "total_count": 130})]) as gh:
            got, error = self.c.runners_of("acct-o/repo-x", complete=True)
        self.assertIsNone(error)
        self.assertEqual(len(got), 130)
        self.assertIn("page=2", gh.call_args.args[0])
        with patch.object(self.c, "runners_of", return_value=(None, "page two failed")), patch.object(self.d, "deliver") as send:
            with self.assertRaises(self.c.Unreadable):
                self.d.tick(self.c, ".", self.doc, self.t, "desk", False, None)
            send.assert_not_called()
        for key in ("workflow_runs", "jobs"):
            with patch.object(self.c, "gh_read", side_effect=[(True, {key: rs[:100], "total_count": 130}), (False, {})]):
                with self.assertRaises(self.c.Unreadable):
                    self.d.pages(self.c, "unused", key)

    def test_fit_ten_samples_and_failure_ratio(self):
        rows = [{"pool": p, "suite": "wharf-tools", "created": self.now, "seconds": 60, "conclusion": "success"}
                for p in ("fixed", "slow") for _ in range(10)]
        result = self.d.fit(self.doc, rows, ["wharf-tools"], self.now)
        self.assertTrue(any(r.get("recommend", "").startswith("eligible") and r["pool"] == "slow" for r in result))
        rows += [{"pool": "slow", "suite": "wharf-tools", "created": self.now, "seconds": 3600, "conclusion": "failure"}]
        self.assertTrue(any(r.get("bug") and r["pool"] == "slow" for r in self.d.fit(self.doc, rows, ["wharf-tools"], self.now)))
        self.assertEqual(fixture()["pools"][1]["tags"], self.doc["pools"][1]["tags"])

    def test_next_day_reopens_only_meter_closures(self):
        self.doc["pools"][-1].update(enabled=False, meter_disabled=True)
        self.doc["pools"][1]["enabled"] = False
        self.path.write_text(json.dumps(self.doc))
        with patch.object(self.c, "garm_plan"):
            self.m.toggle(self.c, ".", self.path, self.doc, False, False)
        rows = self.m.read(self.path)["pools"]
        self.assertTrue(rows[-1]["enabled"])
        self.assertFalse(rows[1]["enabled"])

    def test_alarms_use_bare_lane_and_keep_quiet_bugs(self):
        stub = self.stub_pools()
        queue = [{"id": 1, "labels": list(self.doc["share_labels"]), "created_at": "2026-12-15T11:40:00Z"}]
        runner = {"name": "extra", "status": "online", "busy": False, "labels": [{"name": t} for t in queue[0]["labels"]]}
        # An extra declared share label must not hide jobs/runners routed by the real bare lane.
        routed = [list(self.doc["share_labels"])]
        self.doc["share_labels"].append("declared-extra")
        out = self.d.notices(self.c, self.doc, list(stub.pools.values()), stub.controller, [runner], queue,
                             routed, {"linux-heavy"}, {"garm_low": self.now - 301, "armed_since": self.now - 301,
                                                       "idle": [self.qkey(queue[0]["labels"], "idle")[len("idle:"):]]}, {"at": self.now - 301, "spent": 80}, self.now)
        self.assertTrue(any(n["key"] == self.qkey(queue[0]["labels"]) and n["loud"] for n in out))
        self.assertTrue(any(n["key"] == self.qkey(queue[0]["labels"], "idle") and not n["loud"] and n["label"] == "bug" for n in out))
        self.assertTrue({"meter-silent", "garm-silent", "budget-80"} <= {n["key"] for n in out})

    def test_deadman_override_validation_and_minute_cron(self):
        path = self.c.common.tool("deadman")
        if path is None:
            self.skipTest("deadman not published with this checkout")
        deadman = load("ci_deadman_config", path)
        config = {"name": "switch", "yards": ["alpha", "ci-desk"], "inbox_repo": "example/logbook", "mention": "@someone",
                  "yard_limits_s": {"ci-desk": 600}}
        target = self.t / "deadman.json"
        target.write_text(json.dumps(config))
        text = deadman.wrangler_toml(deadman.load_config(str(target)))
        self.assertIn('crons = ["* * * * *"]', text)
        self.assertIn("YARD_LIMITS_S", text)
        config["yard_limits_s"] = {"unknown": 600}
        target.write_text(json.dumps(config))
        with self.assertRaises(deadman.Refused):
            deadman.load_config(str(target))

    def test_meter_marker_survives_schema_reload_and_later_ticks(self):
        with patch.object(self.c, "garm_plan"):
            self.m.toggle(self.c, ".", self.path, self.doc, True, False, live=[])
            closed = self.c.garm_doc(self.path)
            self.assertTrue(closed["pools"][-1]["meter_disabled"])
            self.m.toggle(self.c, ".", self.path, closed, True, False, live=[])
            self.m.toggle(self.c, ".", self.path, self.c.garm_doc(self.path), False, False)
        reopened = self.c.garm_doc(self.path)
        self.assertTrue(reopened["pools"][-1]["enabled"])
        self.assertIs(reopened["pools"][-1]["meter_disabled"], False)
        for invalid in ("true", 1, None):
            reopened["pools"][-1]["meter_disabled"] = invalid
            self.path.write_text(json.dumps(reopened))
            with self.assertRaises(self.c.Refusal):
                self.c.garm_doc(self.path)

    def test_admission_reserves_full_new_job_lifetimes_near_ceiling(self):
        now = self.m.epoch("2026-12-31T12:00:00Z")
        state = {"prev": {"at": now}, "resources": {}, "ledger": [
            {"at": now, "from": now - 60, "seconds": 60, "usd": 99.90}]}
        stub, api = self.stub_pools(), Mock()
        api.instances.return_value = []
        for compute_rate in (.08, 0):  # storage + addresses alone also exceed the remaining ten cents
            with self.subTest(compute_rate=compute_rate):
                self.doc["money"]["usd_hour"]["n4a-standard-2"]["demand"] = compute_rate
                self.path.write_text(json.dumps(self.doc))
                self.m.save(self.t / "meter.json", state)
                with patch.object(self.m, "service"), patch.object(self.m.time, "time", return_value=now), \
                        patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.m, "peer", return_value=self.b), \
                        patch.object(self.c, "garm_api", return_value=api), \
                        patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                        patch.object(self.c, "runners_of", return_value=([], None)), patch.object(self.c, "garm_plan", side_effect=self.shuts_rent_a), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 0)
                receipt = self.m.read(self.t / "meter.json")
                self.assertAlmostEqual(receipt["spent"], 99.90)
                self.assertEqual(receipt["limit"], 100)
                self.assertTrue(receipt["closed"])
                self.assertFalse(self.c.garm_doc(self.path)["pools"][-1]["enabled"])

    def test_image_inventory_bills_owned_and_deprecated_images_only(self):
        calls = []
        def gcloud(args, **kwargs):
            calls.append(args)
            if args[1] == "logging" or args[2] != "images":
                return Mock(returncode=0, stdout="[]", stderr="")
            project = args[args.index("--project") + 1]
            row = {"id": "own", "diskSizeGb": "10", "creationTimestamp": "2026-12-15T11:00:00Z",
                   "selfLink": "https://www.googleapis.com/compute/v1/projects/%s/global/images/own" % project}
            rows = [row, dict(row, id="deprecated", diskSizeGb="20", deprecated={"state": "DEPRECATED"}),
                    dict(row, id="public", diskSizeGb="10000", selfLink="https://www.googleapis.com/compute/v1/projects/public-images/global/images/base")]
            return Mock(returncode=0, stdout=json.dumps(rows), stderr="")
        with patch.object(self.m.subprocess, "run", side_effect=gcloud):
            resources, _ = self.m.inventory(self.doc, self.now)
        self.assertEqual(len(resources), 4)
        self.assertAlmostEqual(sum(r["usd_per_hour"] for r in resources.values()), .003)
        for args in (a for a in calls if a[1:3] == ["compute", "images"]):
            self.assertIn("--no-standard-images", args)
            self.assertIn("--show-deprecated", args)
        with patch.object(self.m.subprocess, "run", return_value=Mock(returncode=0, stdout='[{"id":"missing-owner"}]', stderr="")):
            with self.assertRaises(ValueError):
                self.m.cloud("images", "images")

    def test_budget_closes_healthy_pool_beside_refusal_or_replacement(self):
        original = copy.deepcopy(self.doc)
        for problem in ("duplicate", "replacement"):
            with self.subTest(problem=problem):
                self.doc = copy.deepcopy(original)
                self.doc["pools"].append(dict(self.doc["pools"][-1], name="rent-ok"))
                stub = self.stub_pools()
                if problem == "duplicate":
                    stub.pools["duplicate"] = dict(stub.pools["pool-rent-a"], id="duplicate")
                else:
                    stub.pools["pool-rent-a"]["provider_name"] = "old-provider"
                self.doc["pools"][-1]["enabled"] = False
                with patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), \
                        patch.object(self.c, "garm_api", return_value=self.c.garm.Api(stub.url, "stub-jwt")), \
                        patch.object(self.c.common, "unattended_caller", return_value=None), \
                        patch.object(self.c, "garm_refusals", side_effect=AssertionError("closure read routing")), contextlib.redirect_stdout(io.StringIO()):
                    self.c.garm_plan(".", self.doc, self.doc["repository"], write=True, budget="close")
                want = {"/api/v1/pools/pool-rent-ok", "/api/v1/pools/pool-rent-a"}
                if problem == "duplicate":
                    want.add("/api/v1/pools/duplicate")
                self.assertEqual({w[1] for w in stub.writes}, want)
                self.assertTrue(all(w[0] == "PUT" and w[2] == {"enabled": False} for w in stub.writes))
                self.assertFalse(any(gp.get("enabled") for gp in stub.pools.values() if gp["runner_prefix"].startswith("rent")))

    def test_closure_reports_rent_it_could_not_disable(self):
        stub = self.stub_pools()
        stub.pools["duplicate"] = dict(stub.pools["pool-rent-a"], id="duplicate")
        api = self.c.garm.Api(stub.url, "stub-jwt")
        real = api.write
        def write(repo_id, ch):
            if ch["id"] == "duplicate":
                raise self.c.garm.ApiError("PUT refused")
            return real(repo_id, ch)
        api.write = write
        with patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), patch.object(self.c, "garm_api", return_value=api), \
                patch.object(self.c.common, "unattended_caller", return_value=None), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(self.c.Refusal, "rent still enabled.*duplicate"):
                self.c.garm_plan(".", self.doc, self.doc["repository"], write=True, budget="close")
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])   # the independent closure still ran

    def admit(self, spent, file_max, pools):
        now = self.m.epoch("2026-12-31T12:00:00Z")
        self.m.save(self.t / "meter.json", {"prev": {"at": now}, "resources": {}, "ledger": [
            {"at": now, "from": now - 60, "seconds": 60, "usd": spent}]})
        self.doc["pools"][-1]["max"] = file_max
        self.path.write_text(json.dumps(self.doc))
        api = Mock()
        api.instances.return_value = []
        with patch.object(self.m, "service"), patch.object(self.m.time, "time", return_value=now), \
                patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_read", return_value=({}, pools, {})), \
                patch.object(self.c, "runners_of", return_value=([], None)), patch.object(self.c, "garm_plan") as apply, \
                contextlib.redirect_stdout(io.StringIO()):
            code = self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json")
        return code, self.m.read(self.t / "meter.json"), apply.call_args.kwargs["budget"]

    def test_admission_reserves_live_capacity_past_a_pending_reduction(self):
        live = [dict(p, enabled=True) for p in self.stub_pools().pools.values()]   # GARM still at max 7
        code, receipt, budget = self.admit(99.50, 1, live)
        self.assertEqual((code, receipt["closed"], budget), (0, True, "close"))
        live = [dict(p, enabled=False) if p["runner_prefix"] == "rent-a" else p for p in live]
        code, receipt, budget = self.admit(99.50, 1, live)   # only the file's one slot can admit
        self.assertEqual((code, receipt["closed"], budget), (0, False, "open"))

    def test_unpriced_live_rent_closes_admission(self):
        live = [dict(p, enabled=True) for p in self.stub_pools().pools.values()]
        live.append(dict(live[-1], id="other", runner_prefix="rent-b", flavor="unpriced-flavor"))
        code, receipt, budget = self.admit(1, 1, live)
        self.assertEqual((code, budget), (3, "close"))
        self.assertNotIn("complete_at", receipt)

    def desk_tick(self, instances=None, cloud=None, pools=None, floor="{}", at=0):
        stub = self.stub_pools()
        if floor is None:
            (self.t / "floor.json").unlink(missing_ok=True)
        else:
            (self.t / "floor.json").write_text(floor)
        api = Mock()
        api.instances.side_effect = instances or (lambda pid: [])
        queued = [{"id": 1, "status": "queued", "labels": list(self.doc["share_labels"]), "created_at": "2026-12-15T11:00:00Z"}]
        with patch.object(self.d.time, "time", return_value=self.now + at), patch.object(self.c, "runners_of", return_value=([], None)), \
                patch.object(self.d, "jobs", return_value=queued), \
                patch.object(self.c, "garm_routed", return_value=([self.doc["share_labels"]], {"linux-heavy"})), \
                patch.object(self.c, "garm_api", return_value=api), \
                patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()) if pools is None else pools, stub.controller)), \
                patch.object(self.d, "health"), patch.object(self.d, "metrics_token", return_value="m-tok"), \
                patch.object(self.m, "cloud", side_effect=cloud or (lambda project, kind: [])), \
                patch.object(self.d, "deliver") as send:
            self.assertEqual(self.d.tick(self.c, ".", self.doc, self.t, "desk", True, None), 0)
        pending, state = send.call_args.args[1], send.call_args.args[2]
        return {n["key"] for n in pending}, state, send.call_args.args[5]

    def test_instance_outage_keeps_github_alarms(self):
        def down(pid):
            raise self.c.garm.ApiError("instances unavailable")
        keys, state, held = self.desk_tick(instances=down)
        self.assertIn(self.qkey(self.doc["share_labels"]), keys)
        self.assertEqual(state["garm_low"], self.now)
        self.assertFalse(any(k.startswith("vm:") for k in keys))

    def test_cloud_outage_holds_vm_recoveries(self):
        def unread(project, kind):
            raise ValueError("cloud proj-a/instances unread")
        keys, state, held = self.desk_tick(cloud=unread)
        self.assertIn(self.qkey(self.doc["share_labels"]), keys)
        self.assertNotIn("garm_low", state)
        self.assertEqual(held, ["vm:", "cloud-silent"])
        self.assertNotIn("cloud-silent", keys)
        ask = Mock()
        ask.issue_state.return_value = (True, None)
        state = {"sent": {"vm:orphan": 7, "carrier:9": 8}}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            self.d.deliver(self.c, [], state, False, self.t / "desk.json", held)
        ask.issue_state.assert_called_once_with(8, "closed", "CI desk: this condition has cleared on a complete snapshot.")
        self.assertEqual(state["sent"], {"vm:orphan": 7})

    def test_outage_keeps_queue_alarm_and_preserves_unverified_recoveries(self):
        queue = [{"id": 1, "labels": list(self.doc["share_labels"]), "created_at": "2026-12-15T11:00:00Z"}]
        state = {"garm_low": self.now - 301, "sent": {self.qkey(queue[0]["labels"]): 41, "garm-silent": 42,
                 "pool-drift:fixed": 43, "runner-drift:one": 44, "carrier:heavy": 45, "fixed-half:fixed": 46, "vm:one": 47}}
        ask = Mock()
        ask.issue_state.return_value = (True, None)
        receipt = {"complete_at": self.now}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            pending = self.d.notices(self.c, self.doc, None, None, [], queue, [self.doc["share_labels"]], {"linux-heavy"}, state, receipt, self.now)
            self.assertIn(self.qkey(queue[0]["labels"]), {n["key"] for n in pending})
            self.d.deliver(self.c, pending, state, False, self.t / "desk.json")
            ask.issue_state.assert_not_called()
            pending = self.d.notices(self.c, self.doc, None, None, [], [], [self.doc["share_labels"]], {"linux-heavy"}, state, receipt, self.now)
            for _ in range(self.d.QUEUE_CLEAR):
                self.d.deliver(self.c, pending, state, False, self.t / "desk.json")
        ask.issue_state.assert_called_once_with(41, "closed", "CI desk: this condition has cleared on a complete snapshot.")
        self.assertEqual(set(state["sent"].values()), set(range(42, 48)))

    def test_outbox_reconciles_and_closes_after_condition_clears(self):
        ask = Mock()
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_open.return_value = (None, "POST response and recovery lookup lost")
        ask.issue_state.return_value = (True, None)
        pending = [{"key": "carrier:1", "body": "queued", "label": "stall", "loud": True}]
        state, path = {}, self.t / "desk.json"
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            with self.assertRaises(self.c.Unreadable):
                self.d.deliver(self.c, pending, state, False, path)
            op = state["outbox"]["carrier:1"]
            ask.issue_by_op.return_value = (None, "lookup unread")
            with self.assertRaises(self.c.Unreadable):
                self.d.deliver(self.c, [], state, False, path)
            self.assertEqual(state["outbox"]["carrier:1"], op)
            ask.issue_by_op.return_value = (51, None)
            self.d.deliver(self.c, [], state, False, path)
        ask.issue_by_op.assert_called_with("example/logbook", op["op"], op["since"])
        ask.issue_state.assert_called_once_with(51, "closed", "CI desk: this condition has cleared on a complete snapshot.")
        self.assertEqual(state["outbox"], {})
        self.assertEqual(state["sent"], {})
        self.assertEqual(ask.issue_open.call_count, 1)

    def test_fit_tick_counts_outside_garm_samples(self):
        rows = [{"id": i + 1, "name": "suite (wharf-tools)", "runner_name": "floor-%d" % i,
                 "created_at": "2026-12-15T11:00:00Z", "started_at": "2026-12-15T11:00:00Z",
                 "completed_at": "2026-12-15T11:01:00Z", "conclusion": "success"} for i in range(10)]
        self.m.save(self.t / "fit-rows.json", {"through": self.now - self.d.FIT_LAG, "rows": self.d.samples(self.doc, rows)})
        output = io.StringIO()
        with patch.object(self.d.time, "time", return_value=self.now), patch.object(self.c, "runners_of", return_value=([], None)), \
                patch.object(self.d, "jobs", return_value=rows), patch.object(self.c, "garm_routed", return_value=([self.doc["share_labels"]], {"linux-heavy"})), \
                patch.object(self.c, "_read_ci_blob", return_value=(json.dumps({"suites": ["wharf-tools"]}), True)), contextlib.redirect_stdout(output):
            self.d.tick(self.c, ".", self.doc, self.t, "fit", True, None)
        report = json.loads(output.getvalue().splitlines()[0])
        fixed = next(r for r in report if r["pool"] == "fixed" and r.get("suite") == "wharf-tools")
        self.assertEqual(fixed["green"], 10)
        self.assertEqual(fixed["failure_rate"], 0)
        self.assertEqual(self.d.owner(self.doc, "rent-a-one"), "rent-a")
        self.assertIsNone(self.d.owner(self.doc, "unknown-one"))

    def test_desk_child_pings_dedicated_yard_through_real_identity_guard(self):
        path = self.c.common.tool("deadman")
        if path is None:
            self.skipTest("deadman not published with this checkout")
        deadman = load("ci_deadman_identity", path)
        floor = Path(self.doc["money"]["floor_state"])
        floor.write_text("{}")
        stub, api = self.stub_pools(), Mock()
        api.instances.return_value = []
        def child(args, **kwargs):
            self.assertEqual(args[-2:], ["ping", "ci-desk"])
            self.assertEqual(kwargs["env"]["DEADMAN_HOST"], "ci-desk")
            with patch.dict(os.environ, kwargs["env"], clear=True), patch.object(deadman.common, "host_name", return_value="controller-host"), \
                    patch.object(deadman, "preset_secret", return_value="short"), patch.object(deadman, "secrets", return_value={}), \
                    patch.object(deadman, "endpoint", return_value="https://switch.example.invalid"), patch.object(deadman, "ping_secret", return_value="short"), \
                    patch.object(deadman, "call", return_value={"ok": True}) as ping:
                deadman.ping({"yards": ["ci-desk"]}, "ci-desk")
                self.assertEqual(ping.call_args.args[0], "https://switch.example.invalid/ping/ci-desk")
            return Mock(returncode=0)
        with patch.object(self.d.time, "time", return_value=self.now), patch.object(self.c, "runners_of", return_value=([], None)), \
                patch.object(self.d, "jobs", return_value=[]), patch.object(self.c, "garm_routed", return_value=([self.doc["share_labels"]], {"linux-heavy"})), \
                patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.d, "health"), patch.object(self.d, "metrics_token", return_value="m-tok"), \
                patch.object(self.m, "cloud", return_value=[]), patch.object(self.d, "deliver"), \
                patch.object(self.d.subprocess, "run", side_effect=child) as run, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.d.tick(self.c, ".", self.doc, self.t, "desk", False, None), 0)
        self.assertEqual(run.call_count, 1)


    # Round 1's confirmed findings (build review of ci-solid-s8), one case or more each.

    def test_closure_runs_in_garm_when_the_pools_file_will_not_write(self):
        for error in (self.c.garm.PoolsError("is a symlink"), PermissionError(13, "Permission denied")):
            with self.subTest(error=type(error).__name__):
                with patch.object(self.c.garm, "write_pool", side_effect=error), patch.object(self.c, "garm_plan") as apply:
                    with self.assertRaisesRegex(self.c.Refusal, "pools file not marked closed"):
                        self.m.toggle(self.c, ".", self.path, self.doc, True, False, live=[])
                self.assertEqual(apply.call_args.kwargs["budget"], "close")
                with patch.object(self.c.garm, "write_pool", side_effect=error), patch.object(self.c, "garm_plan") as apply, \
                        patch.object(self.m, "service"), patch.object(self.m, "peer", return_value=self.b), \
                        patch.object(self.m, "inventory", side_effect=ValueError("cloud unread")), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 3)
                self.assertEqual(apply.call_args.kwargs["budget"], "close")

    def test_ledger_folds_past_days_and_drops_past_months(self):
        now = self.m.epoch("2026-12-15T12:00:00Z")
        rows = []
        for minute in range(0, 3 * 24 * 60):   # three days of minute rows up to now, plus zero-dollar rows
            at = now - 3 * 86400 + minute * 60
            rows.append({"at": at + 60, "vm": "p/vm/1", "from": at, "seconds": 60, "usd": .001, "priced": "2026-12-01"})
            rows.append({"at": at + 60, "vm": "p/vm-address/1", "from": at, "seconds": 60, "usd": 0, "priced": "2026-12-01"})
        rows.append({"at": now - 20 * 86400, "vm": "p/vm/old", "from": now - 21 * 86400, "seconds": 3600, "usd": 5})
        folded = self.m.compact(rows, now)
        self.assertLess(len(folded), 12 * 60 + 5)
        self.assertAlmostEqual(self.b.month_spend(folded, now), self.b.month_spend(rows, now))
        self.assertAlmostEqual(self.m.allowance(self.b, folded, 100, now), self.m.allowance(self.b, rows, 100, now))
        self.assertEqual(self.m.compact(folded, now), folded)
        january = self.m.epoch("2027-01-01T00:30:00Z")
        self.assertEqual(self.b.month_spend(self.m.compact(rows, january), january), self.b.month_spend(rows, january))
        self.assertFalse(any(r["from"] + r["seconds"] <= self.m.epoch("2027-01-01T00:00:00Z") for r in self.m.compact(rows, january)))

    def test_resources_stopped_before_the_month_leave_the_receipt(self):
        gone = {"p/vm/9": {"name": "p/vm/9", "status": "TERMINATED", "last_start": self.now - 40 * 86400,
                           "last_stop": self.now - 35 * 86400, "usd_per_hour": 1}}
        state = {"prev": {"at": self.now - 60, "running": [], "off": {"p/vm/9": self.now - 60}}, "resources": gone, "ledger": []}
        after = self.m.account(self.b, state, {}, self.now, "2026-12-01")
        self.assertNotIn("p/vm/9", after["resources"])
        self.assertNotIn("p/vm/9", after["prev"]["off"])

    def test_budget_closure_holds_for_the_rest_of_the_day(self):
        day = self.m.epoch("2026-12-15T12:00:00Z")
        live = [dict(p, enabled=True) for p in self.stub_pools().pools.values()]
        state = {"prev": {"at": day}, "resources": {}, "ledger": [], "closed_day": "2026-12-15"}
        for now, closed in ((day, True), (day + 13 * 3600, False)):
            self.m.save(self.t / "meter.json", dict(state, prev={"at": now}))
            api = Mock()
            api.instances.return_value = []
            with patch.object(self.m, "service"), patch.object(self.m.time, "time", return_value=now), \
                    patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.m, "peer", return_value=self.b), \
                    patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_read", return_value=({}, live, {})), \
                    patch.object(self.c, "runners_of", return_value=([], None)), patch.object(self.c, "garm_plan") as apply, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 0)
            self.assertEqual(self.m.read(self.t / "meter.json")["closed"], closed, now)
            self.assertEqual(apply.call_args.kwargs["budget"], "close" if closed else "open")

    def test_refused_idle_delete_does_not_stop_the_rest(self):
        stub = self.stub_pools()
        stub.instances["pool-rent-a"] = [{"id": "i1", "name": "rent-a-raced"}, {"id": "i2", "name": "rent-a-idle"}]
        runners = [{"name": n, "status": "online", "busy": False} for n in ("rent-a-raced", "rent-a-idle")]
        api = Mock()
        api.instances.side_effect = lambda pid: stub.instances.get(pid, [])
        api.call.side_effect = [self.c.garm.ApiError("HTTP 409 runner is busy"), {}]
        receipt = {"at": self.now, "ledger": [], "resources": {}, "prev": {"at": self.now}}
        with patch.object(self.m, "service"), patch.object(self.m.time, "time", return_value=self.now), \
                patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "account", return_value=receipt), patch.object(self.m, "allowance", return_value=0), \
                patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.c, "runners_of", return_value=(runners, None)), patch.object(self.c, "garm_plan"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 0)
        self.assertEqual([call.args[1] for call in api.call.call_args_list], ["/instances/rent-a-raced", "/instances/rent-a-idle"])
        self.assertEqual(self.m.read(self.t / "meter.json")["complete_at"], self.now)

    def test_every_vendor_session_is_refused_the_timers(self):
        self.doc["money"]["host"] = "this-host"
        for marker in self.m.SESSION_MARKERS:
            with self.subTest(marker=marker), patch.dict(os.environ, {marker: "1"}), \
                    patch.object(self.c.common, "unattended_caller", return_value=None), \
                    patch.object(self.c.common, "host_name", return_value="this-host"):
                with self.assertRaises(self.c.Refusal):
                    self.m.service(self.c, self.doc, False)
        self.assertIn("GEMINI_CLI", self.m.SESSION_MARKERS)
        self.assertIn("AGY_SESSION_ID", self.m.SESSION_MARKERS)

    def test_money_refuses_unpriced_shapes_and_a_second_pool_per_project(self):
        doc = copy.deepcopy(self.doc)
        doc["money"]["usd_hour"]["n4a-standard-2"]["spot"] = float("nan")
        with self.assertRaises(ValueError):
            self.m.money(doc)
        doc = copy.deepcopy(self.doc)
        doc["money"]["usd_hour"]["n4a-standard-2"]["demand"] = -1
        with self.assertRaises(ValueError):
            self.m.money(doc)
        doc = copy.deepcopy(self.doc)
        doc["pools"].append(dict(doc["pools"][-1], name="rent-b"))
        with self.assertRaisesRegex(ValueError, "one rented pool per GCP project"):
            self.m.money(doc)
        self.m.money(self.doc)

    def test_admission_skips_disabled_pools_and_billed_residents(self):
        live = [dict(p, enabled=True) for p in self.stub_pools().pools.values()]
        whole = self.m.admission(self.doc, live)
        doc = copy.deepcopy(self.doc)
        doc["pools"].append(dict(doc["pools"][-1], name="rent-spare", enabled=False))
        self.assertAlmostEqual(self.m.admission(doc, live), whole)
        doc["pools"][-1]["meter_disabled"] = True   # the meter's own closure still reserves: it may reopen
        self.assertGreater(self.m.admission(doc, live), whole)
        rent = next(p for p in live if p["runner_prefix"] == "rent-a")
        residents = {rent["id"]: [{"name": "rent-a-1"}, {"name": "rent-a-2"}]}
        self.assertAlmostEqual(self.m.admission(self.doc, live, residents, {"rent-a-1"}), whole * 6 / 7)
        self.assertAlmostEqual(self.m.admission(self.doc, live, residents, set()), whole)   # no VM yet: still reserved

    def test_outbox_bounds_lookups_and_retires_cleared_unfiled_ops(self):
        ask = Mock()
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_by_op.return_value = (None, None)
        ask.issue_open.return_value = (None, "HTTP 502")
        state = {}
        pending = [{"key": "queue:9", "body": "b", "label": "stall", "loud": True}]
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            with self.assertRaises(self.c.Unreadable):
                self.d.deliver(self.c, pending, state, False, self.t / "desk.json")
            entry = state["outbox"]["queue:9"]
            self.assertTrue(entry["since"])
            self.assertEqual(ask.issue_open.call_args.kwargs["since"], entry["since"])
            self.d.deliver(self.c, [], state, False, self.t / "desk.json")
        self.assertEqual(ask.issue_by_op.call_args.args[1:], (entry["op"], entry["since"]))
        self.assertEqual(state["outbox"], {})

    def test_orphan_needs_absence_from_both_instance_reads(self):
        reads = iter([[], [{"name": "rent-a-new"}]])
        vms = [{"name": "rent-a-new", "creationTimestamp": "2026-12-15T11:59:00Z"},
               {"name": "rent-a-orphan", "creationTimestamp": "2026-12-15T11:59:00Z"}]
        keys, _, held = self.desk_tick(instances=lambda pid: next(reads) if pid == "pool-rent-a" else [],
                                       cloud=lambda project, kind: vms)
        self.assertIn("vm:rent-a-orphan", keys)
        self.assertNotIn("vm:rent-a-new", keys)
        self.assertEqual(held, [])

    def test_fit_splits_days_past_githubs_thousand_runs(self):
        start = int(self.m.epoch("2026-12-08T00:00:00Z"))
        def gh(path):
            a, b = (self.m.epoch(t) for t in path.split("created=")[1].split("&")[0].split(".."))
            return True, {"total_count": 1600 if b - a > 43200 else 600, "workflow_runs": []}
        with patch.object(self.c, "gh_read", side_effect=gh):
            got = self.d.windows(self.c, "acct-o/repo-x", start, start + 86400)
        self.assertEqual(len(got), 2)
        with patch.object(self.c, "gh_read", return_value=(True, {"total_count": 5000, "workflow_runs": []})):
            with self.assertRaises(self.c.Unreadable):
                self.d.windows(self.c, "acct-o/repo-x", start, start + 30)

    def test_metrics_use_their_own_token_and_failures_stay_an_outage(self):
        with patch.dict(os.environ, {"GARM_METRICS_JWT": ""}):
            with self.assertRaisesRegex(ValueError, "metrics token"):
                self.d.metrics_token(self.c, self.doc)
        with patch.dict(os.environ, {"GARM_METRICS_JWT": "m-tok"}):
            self.assertEqual(self.d.metrics_token(self.c, self.doc), "m-tok")
        seen = {}
        class Body:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self):
                return b"garm_health 1\n"
        def urlopen(req, timeout):
            seen["auth"] = req.get_header("Authorization")
            return Body()
        api = Mock(url="http://garm.invalid", token="adm")
        with patch.object(self.d.urllib.request, "urlopen", side_effect=urlopen):
            self.d.health(api, "m-tok")
        self.assertEqual(seen["auth"], "Bearer m-tok")
        import http.client
        with patch.object(self.d.urllib.request, "urlopen", side_effect=http.client.IncompleteRead(b"")):
            with self.assertRaises(ValueError):
                self.d.health(api, "m-tok")
        bad = self.d.garm.validate(dict(self.doc, controller=dict(self.doc["controller"], metrics_token="raw")))
        self.assertTrue(any("metrics_token" in line for line in bad))

    def test_fit_bug_files_again_after_a_week_without_it(self):
        state_path = self.t / "fit.json"
        self.m.save(state_path, {"sent": {"fit:slow:wharf-tools": 5, "queue:1": 6}})
        self.m.save(self.t / "fit-rows.json", {"through": self.now - self.d.FIT_LAG, "rows": {}})
        with patch.object(self.c, "runners_of", return_value=([], None)), patch.object(self.d, "jobs", return_value=[]), \
                patch.object(self.c, "garm_routed", return_value=([self.doc["share_labels"]], set())), \
                patch.object(self.c, "_read_ci_blob", return_value=(json.dumps({"suites": []}), True)), \
                patch.object(self.d, "deliver") as send, contextlib.redirect_stdout(io.StringIO()):
            with patch.object(self.d.time, "time", return_value=self.now):
                self.d.tick(self.c, ".", self.doc, self.t, "fit", True, None)
        self.assertEqual(send.call_args.args[2]["sent"], {"queue:1": 6})

    def test_deadman_ping_survives_a_bad_limit_map(self):
        path = self.c.common.tool("deadman")
        if path is None:
            self.skipTest("deadman not published with this checkout")
        deadman = load("ci_deadman_ping_limits", path)
        target = self.t / "deadman.json"
        target.write_text(json.dumps({"name": "switch", "yards": ["alpha"], "inbox_repo": "example/logbook",
                                      "mention": "@someone", "yard_limits_s": {"ci-desk": 600.0}}))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(deadman.load_config(str(target), missing_ok=True, strict_limits=False)["yard_limits_s"], {})
        self.assertIn("ignored", err.getvalue())
        with self.assertRaises(deadman.Refused):
            deadman.load_config(str(target))

    def test_backlog_pages_once_per_label_set(self):
        labels = list(self.doc["share_labels"])
        queue = [{"id": i, "labels": labels, "created_at": "2026-12-15T11:00:00Z"} for i in range(40)]
        out = self.d.notices(self.c, self.doc, None, None, [], queue, [labels], {"linux-heavy"}, {}, {"complete_at": self.now}, self.now)
        loud = [n for n in out if n["key"].startswith("queue:")]
        self.assertEqual(len(loud), 1)
        self.assertIn("39", loud[0]["body"])

    def test_disabled_fixed_pool_is_not_half_down(self):
        stub = self.stub_pools()
        fixed = next(p for p in self.doc["pools"] if self.doc["hosts"][p["host"]]["class"] == "fixed")
        fixed["enabled"] = False
        self.doc["outside_garm"] = []
        queue = [{"id": 1, "labels": list(fixed["tags"]), "created_at": "2026-12-15T11:59:00Z"}]
        out = self.d.notices(self.c, self.doc, list(stub.pools.values()), stub.controller, [], queue,
                             [list(fixed["tags"])], {"linux-heavy"}, {}, {"complete_at": self.now}, self.now)
        self.assertNotIn("fixed-half:" + fixed["name"], {n["key"] for n in out})

    def test_fit_needs_no_baseline_for_a_suite_the_pool_never_ran(self):
        rows = [{"pool": p, "suite": "wharf-tools", "created": self.now, "seconds": 60, "conclusion": "success"}
                for p in ("fixed", "slow") for _ in range(10)]
        rows.append({"pool": "slow", "suite": "x64-only", "created": self.now, "seconds": 60, "conclusion": "success"})
        result = self.d.fit(self.doc, rows, ["wharf-tools"], self.now)
        self.assertTrue(any(r.get("recommend", "").startswith("eligible") and r["pool"] == "fixed" for r in result))

    def test_deleted_issue_drops_its_key_and_keeps_the_tick(self):
        ask = Mock()
        ask.issue_state.return_value = (False, "the comment: HTTP 410")
        state = {"sent": {"carrier:gone": 9}}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask), \
                contextlib.redirect_stdout(io.StringIO()):
            self.d.deliver(self.c, [], state, False, self.t / "desk.json")
        self.assertEqual(state["sent"], {})
        # One moved to another repository answers 301 for good: the recovery after it still goes out.
        ask.issue_state.side_effect = [(False, "the closed: HTTP 301"), (True, None)]
        state = {"sent": {"carrier:moved": 7, "carrier:next": 8}}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask), \
                contextlib.redirect_stdout(io.StringIO()):
            self.d.deliver(self.c, [], state, False, self.t / "desk.json")
        self.assertEqual(state["sent"], {})
        self.assertEqual([call.args[0] for call in ask.issue_state.call_args_list[-2:]], [7, 8])
        ask.issue_state.side_effect = None
        ask.issue_state.return_value = (False, "the closed: HTTP 502")
        state = {"sent": {"carrier:later": 10}}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            with self.assertRaises(self.c.Unreadable):
                self.d.deliver(self.c, [], state, False, self.t / "desk.json")

    def test_reopen_leaves_an_operator_stop_in_garm(self):
        stub = self.stub_pools()
        rent = stub.pools["pool-rent-a"]
        rent["enabled"] = False   # stopped on GARM's side; the file row stays enabled and unmarked
        api = Mock()
        api.instances.return_value = []
        with patch.object(self.c, "garm_api", return_value=api), \
                patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.c, "garm_refusals", return_value=[]), contextlib.redirect_stdout(io.StringIO()):
            self.m.toggle(self.c, ".", self.path, self.doc, False, False)
        api.write.assert_not_called()

    def test_recovery_404_needs_a_readable_logbook(self):
        ask = Mock()
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_state.return_value = (False, "the comment: HTTP 404")
        path = self.t / "desk.json"
        for status in (200, 404, 403, 0):
            with self.subTest(status=status):
                state = {"sent": {"carrier:gone": 9}, "outbox": {}}
                self.m.save(path, state)
                ask.gh_api.return_value = (status, {}, None if status == 200 else "HTTP %s" % status)
                with patch.object(self.c.common, "tool", return_value="/stub/ask"), \
                        patch.object(self.m, "peer", return_value=ask), contextlib.redirect_stdout(io.StringIO()):
                    if status == 200:
                        self.d.deliver(self.c, [], state, False, path)
                        self.assertEqual(self.m.read(path)["sent"], {})
                    else:
                        with self.assertRaisesRegex(self.c.Unreadable, "logbook unread"):
                            self.d.deliver(self.c, [], state, False, path)
                        self.assertEqual(state["sent"], {"carrier:gone": 9})
                        self.assertEqual(self.m.read(path)["sent"], {"carrier:gone": 9})
                ask.gh_api.assert_called_with("GET", "/repos/example/logbook")
        # Restored access retries the same issue instead of filing a duplicate.
        ask.issue_state.return_value = (True, None)
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            self.d.deliver(self.c, [], state, False, path)
        self.assertEqual(self.m.read(path)["sent"], {})
        ask.issue_open.assert_not_called()

    def test_recovery_404_keeps_its_key_when_the_logbook_is_unconfigured(self):
        ask = Mock()
        ask.logbook.return_value = (None, "no logbook configured")
        ask.issue_state.return_value = (False, "the closed: HTTP 404")
        state = {"sent": {"carrier:later": 10}}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            with self.assertRaisesRegex(self.c.Unreadable, "no logbook configured"):
                self.d.deliver(self.c, [], state, False, self.t / "desk.json")
        self.assertEqual(state["sent"], {"carrier:later": 10})
        ask.gh_api.assert_not_called()

    def test_refused_reopening_keeps_the_meter_mark(self):
        rent = next(p for p in self.doc["pools"] if self.doc["hosts"][p["host"]]["class"] == "rented")
        rent.update(enabled=False, meter_disabled=True)
        self.path.write_text(json.dumps(self.doc))
        with patch.object(self.c, "garm_plan", side_effect=self.c.Refusal("meter reopening refused: R2")) as plan:
            with self.assertRaises(self.c.Refusal):
                self.m.toggle(self.c, ".", self.path, self.doc, False, False)
        self.assertEqual(plan.call_args.kwargs["reopen"], {rent["name"]})
        row = next(p for p in self.m.read(self.path)["pools"] if p["name"] == rent["name"])
        self.assertTrue(row["meter_disabled"])
        self.assertFalse(row["enabled"])

    def test_renamed_provider_move_still_rents(self):
        pools = [{"id": "old", "runner_prefix": "rent-old", "provider_name": "gcp-gone", "enabled": True}]
        self.assertEqual([p["id"] for p in self.m.rented_live(self.doc, pools)], ["old"])
        fixed = next(h for h in self.doc["hosts"].values() if h["class"] != "rented")
        pools.append({"id": "fx", "runner_prefix": "fx", "provider_name": fixed["provider"], "enabled": True})
        self.assertEqual([p["id"] for p in self.m.rented_live(self.doc, pools)], ["old"])

    def test_any_failure_closes_rent_and_the_alarm_stops_before_it(self):
        calls = []
        def toggle(c, repo, path, doc, closed, dry, receipt, state_path, live=None):
            calls.append((closed, self.m.signal.alarm(0), receipt))
            return doc
        with patch.object(self.m, "read", return_value=[]), patch.object(self.m, "peer", return_value=Mock()), \
                patch.object(self.m, "inventory", side_effect=AttributeError("'list' object has no attribute 'get'")), \
                patch.object(self.m, "toggle", side_effect=toggle), patch.object(self.m, "service"), \
                patch.object(self.m, "save"), contextlib.redirect_stdout(io.StringIO()):
            self.m.signal.alarm(30)
            try:
                rc = self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json")
            finally:
                self.m.signal.alarm(0)
        self.assertEqual(rc, 3)
        self.assertEqual(calls, [(True, 0, None)])   # a receipt that is no object is never written over

    def test_flavor_priced_as_a_number_is_refused(self):
        self.doc["money"]["usd_hour"]["n4a-standard-2"] = .08
        with self.assertRaises(ValueError):
            self.m.money(self.doc)

    def test_unmarked_closure_reopens_from_the_receipt(self):
        for kind in ("edited", "symlink"):
            with self.subTest(kind=kind):
                stub = self.stub_pools()
                path = self.path
                changed = copy.deepcopy(self.doc)
                changed["money"]["priced"] = "2026-12-02"
                self.path.write_text(json.dumps(changed))
                if kind == "symlink":
                    path = self.t / "linked-pools.json"
                    path.symlink_to(self.path)
                state_path = self.t / (kind + "-meter.json")
                with patch.object(self.m, "service"), patch.object(self.m, "inventory", return_value=({}, [])), \
                        patch.object(self.m, "peer", return_value=self.b), \
                        patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), \
                        patch.object(self.c, "garm_api", return_value=self.c.garm.Api(stub.url, "stub-jwt")), \
                        patch.object(self.c, "runners_of", return_value=([], None)), \
                        patch.object(self.c.common, "unattended_caller", return_value=None), \
                        patch.object(self.c, "garm_refusals", return_value=[]), contextlib.redirect_stdout(io.StringIO()):
                    with patch.object(self.m.time, "time", return_value=self.now), \
                            patch.object(self.m, "allowance", return_value=0):
                        self.assertEqual(self.m.meter(self.c, ".", self.doc, path, state_path), 3)
                    receipt = self.m.read(state_path)
                    self.assertEqual(receipt["meter_closed"], ["rent-a"])
                    self.assertNotIn("complete_at", receipt)
                    self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
                    self.assertNotIn("meter_disabled", self.m.read(path)["pools"][-1])
                    # A refused reopening must preserve the durable ownership for another tick.
                    with patch.object(self.m.time, "time", return_value=self.now + 86400), \
                            patch.object(self.m, "allowance", return_value=100), \
                            patch.object(self.c, "garm_refusals", return_value=["R2 test refusal"]):
                        with self.assertRaisesRegex(self.c.Refusal, "reopening refused"):
                            self.m.meter(self.c, ".", self.c.garm_doc(path), path, state_path)
                    self.assertEqual(self.m.read(state_path)["meter_closed"], ["rent-a"])
                    with patch.object(self.m.time, "time", return_value=self.now + 86460), \
                            patch.object(self.m, "allowance", return_value=100):
                        if kind == "symlink":
                            with self.assertRaisesRegex(self.c.garm.PoolsError, "symlink"):
                                self.m.meter(self.c, ".", self.c.garm_doc(path), path, state_path)
                        else:
                            self.assertEqual(self.m.meter(self.c, ".", self.c.garm_doc(path), path, state_path), 0)
                    self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
                    self.assertEqual(self.m.read(state_path)["meter_closed"], [])

    def test_receipt_closure_does_not_override_an_operator_file_stop(self):
        self.doc["pools"][-1]["enabled"] = False
        self.path.write_text(json.dumps(self.doc))
        receipt = {"meter_closed": ["rent-a"]}
        with patch.object(self.c, "garm_plan") as plan:
            self.m.toggle(self.c, ".", self.path, self.doc, False, False, receipt, self.t / "meter.json")
        self.assertEqual(plan.call_args.kwargs["reopen"], set())
        self.assertFalse(self.m.read(self.path)["pools"][-1]["enabled"])
        # The operator's file stop took the closure over: the receipt lets go, so a later GARM-alone stop holds.
        self.assertEqual(self.m.read(self.t / "meter.json")["meter_closed"], [])
        self.doc["pools"][-1]["enabled"] = True
        self.path.write_text(json.dumps(self.doc))
        with patch.object(self.c, "garm_plan") as plan:
            self.m.toggle(self.c, ".", self.path, self.doc, False, False, receipt, self.t / "meter.json")
        self.assertEqual(plan.call_args.kwargs["reopen"], set())

    def test_closure_leaves_a_garm_alone_stop_unmarked(self):
        stub = self.stub_pools()
        stub.pools["pool-rent-a"]["enabled"] = False   # the operator's stop in GARM; the file row stays enabled
        with patch.object(self.c, "garm_plan"):
            self.m.toggle(self.c, ".", self.path, self.doc, True, False, {}, self.t / "meter.json", list(stub.pools.values()))
        row = self.m.read(self.path)["pools"][-1]
        self.assertNotIn("meter_disabled", row)
        self.assertNotIn("enabled", row)
        with patch.object(self.c, "garm_plan") as plan:
            self.m.toggle(self.c, ".", self.path, self.m.read(self.path), False, False, {}, self.t / "meter.json")
        self.assertEqual(plan.call_args.kwargs["reopen"], set())
        for plan, mark in ((None, False), (self.shuts_rent_a, True)):   # GARM unread: marked once GARM took it
            with patch.object(self.c, "garm_plan", side_effect=plan), patch.object(self.c, "garm_api", side_effect=OSError("GARM down")):
                self.m.toggle(self.c, ".", self.path, self.m.read(self.path), True, False, {}, self.t / "meter.json")
            self.assertEqual("meter_disabled" in self.m.read(self.path)["pools"][-1], mark)

    def test_torn_receipt_is_never_written_over_by_a_closure(self):
        stub = self.stub_pools()
        state_path = self.t / "meter.json"
        state_path.write_text('{"ledger": [{"usd": 42}')
        with patch.object(self.m, "service"), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), \
                patch.object(self.c, "garm_api", return_value=self.c.garm.Api(stub.url, "stub-jwt")), \
                patch.object(self.c.common, "unattended_caller", return_value=None), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, state_path), 3)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        self.assertEqual(state_path.read_text(), '{"ledger": [{"usd": 42}')
        self.assertTrue(self.m.read(self.path)["pools"][-1]["meter_disabled"])

    def test_partial_closure_records_only_successful_garm_writes(self):
        stub = self.stub_pools()
        stub.pools["pool-other"] = dict(stub.pools["pool-rent-a"], id="pool-other", runner_prefix="other")
        stub.pools["pool-stopped"] = dict(stub.pools["pool-rent-a"], id="pool-stopped", runner_prefix="stopped", enabled=False)
        recorded = []
        real_api = self.c.garm.Api(stub.url, "stub-jwt")
        def write(repo, change):
            if change["name"] == "other":
                raise self.c.garm.ApiError("HTTP 503")
            return real_api.write(repo, change)
        api = Mock(wraps=real_api)
        api.write.side_effect = write
        with patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), \
                patch.object(self.c, "garm_api", return_value=api), \
                patch.object(self.c.common, "unattended_caller", return_value=None), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(self.c.Refusal, "rent still enabled"):
                self.c.garm_plan(".", self.doc, self.doc["repository"], write=True, budget="close", on_closed=recorded.append)
        self.assertEqual(recorded, ["rent-a"])
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        self.assertTrue(stub.pools["pool-other"]["enabled"])

    def test_closure_receipt_failure_does_not_skip_other_disables(self):
        stub = self.stub_pools()
        stub.pools["pool-other"] = dict(stub.pools["pool-rent-a"], id="pool-other", runner_prefix="other")
        record = Mock(side_effect=[PermissionError("receipt unwritable"), None])
        with patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), \
                patch.object(self.c, "garm_api", return_value=self.c.garm.Api(stub.url, "stub-jwt")), \
                patch.object(self.c.common, "unattended_caller", return_value=None), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(self.c.Refusal, "closure receipt unsaved.*rent-a: receipt unwritable") as raised:
                self.c.garm_plan(".", self.doc, self.doc["repository"], write=True, budget="close", on_closed=record)
        self.assertNotIn("rent still enabled", str(raised.exception))   # GARM read every rented pool back off
        self.assertEqual([call.args[0] for call in record.call_args_list], ["rent-a", "other"])
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        self.assertFalse(stub.pools["pool-other"]["enabled"])

    def test_deleted_lifetimes_bill_without_holding_rent_shut(self):
        audit = [{"protoPayload": {"methodName": m}, "resource": {"labels": {"instance_id": "77"}}, "timestamp": at}
                 for m, at in (("v1.compute.instances.insert", "2026-12-02T10:00:00Z"),
                               ("v1.compute.instances.delete", "2026-12-02T11:00:00Z"))]
        with patch.object(self.m, "cloud", lambda project, kind: []), \
                patch.object(self.m.subprocess, "run", return_value=Mock(returncode=0, stdout=json.dumps(audit))):
            resources, _ = self.m.inventory(self.doc, self.now)
            self.assertEqual(resources["images/vm/77"]["usd_per_hour"], self.m.dearest(self.m.money(self.doc)))
            seen = {"images/vm/77": {"usd_per_hour": .5}}
            resources, _ = self.m.inventory(self.doc, self.now, seen)
            self.assertEqual(resources["images/vm/77"]["usd_per_hour"], .5)
            self.assertEqual(resources["images/vm/77"]["last_stop"], self.m.epoch("2026-12-02T11:00:00Z"))
        # Seen alive across the 1st: this month's audit holds its delete alone, still its stop.
        with patch.object(self.m, "cloud", lambda project, kind: []), \
                patch.object(self.m.subprocess, "run", return_value=Mock(returncode=0, stdout=json.dumps(audit[1:]))):
            resources, _ = self.m.inventory(self.doc, self.now, {"images/vm/77": {"usd_per_hour": .5, "last_start": 1}})
            self.assertEqual((resources["images/vm/77"]["last_start"], resources["images/vm/77"]["last_stop"]),
                             (1, self.m.epoch("2026-12-02T11:00:00Z")))
            resources, _ = self.m.inventory(self.doc, self.now)
            self.assertNotIn("images/vm/77", resources)   # unseen with no insert: nothing to bill from

    def test_stopped_legacy_vm_beside_a_rented_pool_keeps_rent_open(self):
        legacy = {"id": "9", "name": "old-burst-1", "creationTimestamp": "2026-10-01T00:00:00Z", "status": "TERMINATED",
                  "machineType": "types/t2d-standard-8", "lastStartTimestamp": "2026-12-03T10:00:00Z",
                  "lastStopTimestamp": "2026-12-03T12:00:00Z"}
        self.doc["money"]["usd_hour"]["t2d-standard-8"] = {"demand": .4, "spot": .1}
        def tick(vm):
            def cloud(project, kind):
                return [vm] if project == "proj-a" and kind == "instances" else []
            with patch.object(self.m, "cloud", cloud), \
                    patch.object(self.m.subprocess, "run", return_value=Mock(returncode=0, stdout="[]")):
                resources, _ = self.m.inventory(self.doc, self.now)
            state = self.m.account(self.b, {}, resources, self.now, "2026-12-01")
            return resources["proj-a/vm/9"], self.b.month_spend(state["ledger"], self.now)
        row, spent = tick(legacy)
        self.assertEqual(row["last_stop"], self.m.epoch("2026-12-03T12:00:00Z"))
        self.assertAlmostEqual(spent, .8, places=4)   # its two hours this month, never the month
        self.assertLess(spent, self.m.allowance(self.b, [], 100, self.now))
        self.assertAlmostEqual(tick(dict(legacy, status="STOPPED"))[1], .8, places=4)
        # Stopped before the month: nothing. Running: from its last start, its address too.
        self.assertEqual(tick(dict(legacy, lastStartTimestamp="2026-11-03T10:00:00Z",
                                   lastStopTimestamp="2026-11-03T12:00:00Z"))[1], 0)
        up = dict(legacy, status="RUNNING", lastStartTimestamp="2026-12-15T11:00:00Z",
                  networkInterfaces=[{"accessConfigs": [{"natIP": "192.0.2.1"}]}])
        row, spent = tick(up)
        self.assertEqual(row["status"], "RUNNING")
        self.assertAlmostEqual(spent, .4 + .005, places=4)
        # GARM's own VMs, by the pool's prefix or GARM's default, stay charged from creation until deletion.
        for name in ("rent-a-Xy12", "garm-xy12"):
            row, spent = tick(dict(legacy, name=name))
            self.assertIsNone(row["last_stop"])
            self.assertAlmostEqual(spent, .4 * 14.5 * 24, places=3)

    def test_seen_vm_deleted_bills_to_its_delete_across_an_outage(self):
        t0, rate = self.now, self.doc["money"]["usd_hour"]["n4a-standard-2"]["demand"]
        vm = {"id": "1", "name": "rent-a-one", "creationTimestamp": "2026-12-15T11:59:00Z",
              "machineType": "types/n4a-standard-2", "status": "RUNNING"}
        def stamp(at):
            return dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat().replace("+00:00", "Z")
        def tick(state, now, alive, events):
            audit = [{"protoPayload": {"methodName": "v1.compute.instances." + m}, "timestamp": stamp(at),
                      "resource": {"labels": {"instance_id": "1"}}} for m, at in events]
            def run(cmd, **kw):
                return Mock(returncode=0, stdout=json.dumps(audit if "proj-a" in cmd else []))
            def cloud(project, kind):
                return [vm] if alive and project == "proj-a" and kind == "instances" else []
            with patch.object(self.m, "cloud", cloud), patch.object(self.m.subprocess, "run", run):
                resources, _ = self.m.inventory(self.doc, now, state.get("resources", {}))
            return self.m.account(self.b, state, resources, now, "2026-12-01")
        state = tick({}, t0, True, [("insert", t0 - 60)])
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], t0), rate / 60, places=5)
        # Deleted a minute later; the reads fail for three hours, so the next good tick is 3 h on.
        state = tick(state, t0 + 3 * 3600, False, [("insert", t0 - 60), ("delete", t0 + 60)])
        self.assertEqual(state["resources"]["proj-a/vm/1"]["last_stop"], t0 + 60)
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], t0), 2 * rate / 60, places=5)

    # The landing review of 2026-12-21: its confirmed findings, one case or more each.

    def fit_gh(self, runs, calls, fail=False):
        def gh(path):
            calls.append(path)
            if fail:
                return False, "HTTP 403: API rate limit exceeded"
            if "per_page=1&" in path:
                return True, {"total_count": len(runs), "workflow_runs": runs[:1]}
            if "/jobs?" in path:
                rid = int(path.split("/runs/")[1].split("/")[0])
                return True, {"total_count": 1, "jobs": [
                    {"id": rid * 10, "name": "suite (wharf-tools)", "runner_name": "floor-1", "conclusion": "success",
                     "created_at": "2026-12-15T08:00:00Z", "started_at": "2026-12-15T08:00:00Z", "completed_at": "2026-12-15T08:01:00Z"}]}
            return True, {"total_count": len(runs), "workflow_runs": runs}
        return gh

    def test_fit_samples_gather_a_bounded_window_each_desk_tick(self):
        path, calls = self.t / "fit-rows.json", []
        with patch.object(self.c, "gh_read", side_effect=self.fit_gh([], calls)):
            self.assertIsNone(self.collect(self.c, "acct-o/repo-x", self.doc, self.t, self.now, False))
        self.assertEqual(calls, [])   # the first tick only sets the cursor
        self.assertEqual(self.m.read(path)["through"], self.now - self.d.FIT_LAG)
        # A day later (1,500 runs a day): one tick reads at most FIT_STEP seconds of runs, a call a run plus two.
        runs = [{"id": i + 1} for i in range(11)]
        later = self.now + 86400
        with patch.object(self.c, "gh_read", side_effect=self.fit_gh(runs, calls)):
            self.assertIsNone(self.collect(self.c, "acct-o/repo-x", self.doc, self.t, later, False))
        self.assertEqual(len(calls), 2 + len(runs))
        store = self.m.read(path)
        self.assertEqual(store["through"], self.now - self.d.FIT_LAG + self.d.FIT_STEP)
        self.assertEqual(len(store["rows"]), len(runs))
        self.assertEqual(next(iter(store["rows"].values()))["pool"], "fixed")
        # A refused read keeps the cursor, so the next tick reads the same window again.
        with patch.object(self.c, "gh_read", side_effect=self.fit_gh(runs, [], fail=True)):
            why = self.collect(self.c, "acct-o/repo-x", self.doc, self.t, later + 60, False)
        self.assertIn("unread", why)
        self.assertEqual(self.m.read(path)["through"], store["through"])
        # A dry run reads and writes nothing back.
        with patch.object(self.c, "gh_read", side_effect=self.fit_gh(runs, [])):
            self.collect(self.c, "acct-o/repo-x", self.doc, self.t, later + 120, True)
        self.assertEqual(self.m.read(path)["through"], store["through"])

    def test_fit_reads_only_its_store_and_refuses_a_stale_one(self):
        with self.assertRaisesRegex(self.c.Unreadable, "stale"):
            self.d.stored(self.c, self.t, self.now)
        self.m.save(self.t / "fit-rows.json", {"through": self.now - self.d.FIT_LAG - self.d.FIT_STALE - 1, "rows": {}})
        with self.assertRaisesRegex(self.c.Unreadable, "stale"):
            self.d.stored(self.c, self.t, self.now)
        self.m.save(self.t / "fit-rows.json", {"through": self.now - self.d.FIT_LAG, "rows": {"1": {"pool": "fixed", "suite": "wharf-tools", "created": self.now, "seconds": 60, "conclusion": "success"}}})
        self.assertEqual(len(self.d.stored(self.c, self.t, self.now)), 1)
        with patch.object(self.c, "runners_of", return_value=([], None)), \
                patch.object(self.d, "jobs", side_effect=AssertionError("the weekly fit makes no bulk read")), \
                patch.object(self.c, "garm_routed", return_value=([self.doc["share_labels"]], set())), \
                patch.object(self.c, "_read_ci_blob", return_value=(json.dumps({"suites": []}), True)) as blob, \
                patch.object(self.d.time, "time", return_value=self.now), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.d.tick(self.c, ".", self.doc, self.t, "fit", True, None), 0)
        self.assertEqual(blob.call_args.kwargs["ref"], "origin/main")

    def test_desk_tick_keeps_its_ping_when_fit_samples_fail(self):
        stub, api = self.stub_pools(), Mock()
        api.instances.return_value = []
        Path(self.doc["money"]["floor_state"]).write_text("{}")
        with patch.object(self.d.time, "time", return_value=self.now), patch.object(self.c.common, "tool", return_value=Path("/x/deadman")), \
                patch.object(self.c, "runners_of", return_value=([], None)), \
                patch.object(self.d, "jobs", return_value=[]), patch.object(self.c, "garm_routed", return_value=([self.doc["share_labels"]], set())), \
                patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.d, "health"), patch.object(self.d, "metrics_token", return_value="m-tok"), \
                patch.object(self.m, "cloud", return_value=[]), patch.object(self.d, "deliver"), \
                patch.object(self.d, "collect", return_value="GitHub workflow_runs unread"), \
                patch.object(self.d.subprocess, "run", return_value=Mock(returncode=0)) as run, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.d.tick(self.c, ".", self.doc, self.t, "desk", False, None), 0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(self.m.read(self.t / "desk.json")["fit_why"], "GitHub workflow_runs unread")

    def test_idle_carrier_files_once_per_label_set(self):
        labels = list(self.doc["share_labels"])
        queue = [{"id": i, "labels": labels, "created_at": "2026-12-15T11:50:00Z"} for i in range(1, 41)]
        runner = {"name": "extra", "status": "online", "busy": False, "labels": [{"name": t} for t in labels]}
        state = {}
        def idles():
            out = self.d.notices(self.c, self.doc, None, None, [runner], queue, [labels], set(), state, {"complete_at": self.now}, self.now)
            return [n for n in out if n["key"].startswith("idle:")]
        self.assertEqual(idles(), [])   # one snapshot may catch a runner about to take its job
        idle = idles()
        self.assertEqual([n["key"] for n in idle], [self.qkey(labels, "idle")])
        self.assertIn("40", idle[0]["body"])
        self.assertFalse(idle[0]["loud"])

    def test_one_failed_file_mark_leaves_the_next_row_marked(self):
        self.doc["pools"].append(dict(self.doc["pools"][-1], name="rent-b"))
        self.path.write_text(json.dumps(self.doc))
        real, calls = self.c.garm.write_pool, []
        def flaky(p, d, row, now=None, backup=True):
            calls.append(row["name"])
            if len(calls) == 1:
                raise OSError("transient I/O")
            return real(p, d, row, now)
        with patch.object(self.m.garm, "write_pool", flaky), patch.object(self.c, "garm_plan"):
            with self.assertRaisesRegex(self.c.Refusal, "transient I/O") as raised:
                self.m.toggle(self.c, ".", self.path, self.doc, True, False, live=[])
        self.assertNotIn("changed since it was read", str(raised.exception))
        rows = {p["name"]: p for p in self.m.read(self.path)["pools"]}
        self.assertTrue(rows[calls[0]].get("enabled", True))
        self.assertFalse(rows[calls[1]]["enabled"])

    def test_a_malformed_seed_is_unread_not_a_traceback(self):
        import csv
        with patch.object(self.m, "service"), patch.object(self.d, "tick", side_effect=csv.Error("field larger than field limit")):
            with self.assertRaisesRegex(self.c.Unreadable, "field larger"):
                self.m.run(self.c, ".", self.doc, self.path, "fit", True, "seed.csv")

    def test_fit_seed_goes_with_fit_only(self):
        with patch.object(self.c, "garm_cmd", side_effect=AssertionError("must not run")), \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.c.main([str(MOD.parent.parent), "--garm", "desk", "--fit-seed", "s1.csv"])
            with self.assertRaises(SystemExit):
                self.c.main([str(MOD.parent.parent), "--fit-seed", "s1.csv"])


    # The landing review's round 2: its confirmed findings, one case each.

    def test_failed_tick_reads_garm_before_marking_an_operator_stop(self):
        stub = self.stub_pools()
        stub.pools["pool-rent-a"]["enabled"] = False   # the operator's stop in GARM alone
        api = self.c.garm.Api(stub.url, "stub-jwt")
        with patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), patch.object(self.c, "garm_api", return_value=api), \
                patch.object(self.c, "garm_plan"):
            # live=None: the tick failed before its own GARM read, so the closure reads GARM itself.
            self.m.toggle(self.c, ".", self.path, self.doc, True, False, {}, self.t / "meter.json")
        self.assertNotIn("meter_disabled", self.m.read(self.path)["pools"][-1])
        with patch.object(self.c, "garm_plan") as plan:
            self.m.toggle(self.c, ".", self.path, self.m.read(self.path), False, False, {}, self.t / "meter.json")
        self.assertEqual(plan.call_args.kwargs["reopen"], set())   # nothing of the operator's reopens

    def test_failed_tick_receipt_says_rent_closed(self):
        self.m.save(self.t / "meter.json", {"at": self.now - 600, "closed": False})
        out = io.StringIO()
        with patch.object(self.m, "service"), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "inventory", side_effect=ValueError("cloud unread")), patch.object(self.c, "garm_plan"), \
                patch.object(self.c, "garm_api", side_effect=OSError("GARM down")), contextlib.redirect_stdout(out):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 3)
        self.assertTrue(json.loads(out.getvalue().splitlines()[-1])["closed"])

    def test_nanosecond_audit_stamps_parse(self):
        self.assertAlmostEqual(self.m.epoch("2026-12-15T12:00:00.123456789Z"), self.now + .123456, places=5)
        self.assertEqual(self.m.epoch("2026-12-15T12:00:00Z"), self.now)

    def test_fit_cursor_skips_what_it_could_not_keep(self):
        path, calls = self.t / "fit-rows.json", []
        self.m.save(path, {"through": self.now - 30 * 86400, "rows": {}})
        with patch.object(self.c, "gh_read", side_effect=self.fit_gh([], calls)):
            self.collect(self.c, "acct-o/repo-x", self.doc, self.t, self.now, False)
        floor = self.now - self.d.FIT_KEEP
        self.assertEqual(self.m.read(path)["through"], floor + self.d.FIT_STEP)
        self.assertIn(self.d.created(floor, floor + self.d.FIT_STEP), calls[0])

    def test_runner_drift_files_once_per_pool(self):
        stub = self.stub_pools()
        lines = ["runner rent-a-%d (pool rent-a): labels [], the file's tags [\"x\"]" % i for i in range(30)]
        lines += ["runner stray: carries the share's labels outside GARM and outside_garm (online)"]
        with patch.object(self.d.garm, "runner_drift", return_value=lines), patch.object(self.d.garm, "plan", return_value=[]):
            out = self.d.notices(self.c, self.doc, list(stub.pools.values()), stub.controller, [], [], [], set(), {},
                                 {"complete_at": self.now}, self.now)
        drift = {n["key"]: n for n in out if n["key"].startswith("runner-drift:")}
        self.assertEqual(sorted(drift), ["runner-drift:outside", "runner-drift:rent-a"])
        self.assertEqual(drift["runner-drift:rent-a"]["body"].count("\n"), 29)
        self.assertFalse(drift["runner-drift:rent-a"]["loud"])


    # The landing review of 2026-12-22: its confirmed findings.
    def test_by_status_vm_bills_a_run_that_ended_inside_an_unread_gap(self):
        self.doc["money"]["usd_hour"]["t2d-standard-8"] = {"demand": .4, "spot": .1}
        def stamp(at):
            return dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat()
        def tick(state, now, status, start, stop):
            vm = {"id": "9", "name": "old-burst-1", "creationTimestamp": "2026-10-01T00:00:00Z", "status": status,
                  "machineType": "types/t2d-standard-8", "lastStartTimestamp": stamp(start), "lastStopTimestamp": stamp(stop)}
            def cloud(project, kind):
                return [vm] if project == "proj-a" and kind == "instances" else []
            with patch.object(self.m, "cloud", cloud), \
                    patch.object(self.m.subprocess, "run", return_value=Mock(returncode=0, stdout="[]")):
                resources, _ = self.m.inventory(self.doc, now)
            return self.m.account(self.b, state, resources, now, "2026-12-01")
        t0, hour = self.now, 3600
        state = tick({}, t0, "TERMINATED", t0 - 60 * 86400, t0 - 59 * 86400)
        self.assertEqual(self.b.month_spend(state["ledger"], t0), 0)
        # Six unread hours: it ran from +1 h to +3 h and again from +5 h. The gap is billed whole, never under.
        state = tick(state, t0 + 6 * hour, "RUNNING", t0 + 5 * hour, t0 + 3 * hour)
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], t0 + 6 * hour), 6 * .4, places=4)
        # Gone from the inventory while running: billed to now, not to that older stop.
        with patch.object(self.m, "cloud", lambda project, kind: []):
            state = self.m.account(self.b, state, {}, t0 + 7 * hour, "2026-12-01")
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], t0 + 7 * hour), 7 * .4, places=4)

    def test_bill_keeps_the_receipts_rate_and_owes_nothing_for_a_free_resource(self):
        def row(rate):
            return {k: {"name": k, "usd_per_hour": r, "last_start": self.now - 3600, "last_stop": None, "status": "RUNNING"}
                    for k, r in (("p/vm/1", .4), ("p/vm-address/1", rate))}
        state = self.m.account(self.b, {}, row(0), self.now, "2026-12-01")
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], self.now), .4, places=5)
        self.assertNotIn("owed", state["prev"])
        # An address that starts to cost is billed from then, never for the free hour before it.
        state = self.m.account(self.b, state, row(.005), self.now + 3600, "2026-12-01")
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], self.now + 3600), .8 + .005, places=5)

    def test_unusable_state_dir_still_closes_rent(self):
        (self.t / "file").write_text("")
        self.doc["money"]["state_dir"] = str(self.t / "file" / "state")
        self.path.write_text(json.dumps(self.doc))
        with patch.object(self.m, "service"), patch.object(self.c, "garm_api"), \
                patch.object(self.c, "garm_read", side_effect=self.c.garm.ApiError("down")), \
                patch.object(self.c, "garm_plan", side_effect=self.shuts_rent_a) as plan:
            with self.assertRaisesRegex(self.c.Unreadable, "Not a directory"):
                self.m.run(self.c, ".", self.doc, self.path, "meter", False)
        self.assertEqual(plan.call_args.kwargs["budget"], "close")
        self.assertFalse(json.loads(self.path.read_text())["pools"][-1]["enabled"])
        # A tick that finds the lock held is skipped: the holder does its work.
        self.doc["money"]["state_dir"] = str(self.t)
        with patch.object(self.m, "service"), patch.object(self.m.fcntl, "flock", side_effect=BlockingIOError("held")), \
                patch.object(self.c, "garm_plan") as plan:
            with self.assertRaises(self.c.Unreadable):
                self.m.run(self.c, ".", self.doc, self.path, "meter", False)
        plan.assert_not_called()

    def test_fit_samples_a_job_that_queued_for_hours(self):
        start = self.now
        self.m.save(self.t / "fit-rows.json", {"through": start - 60, "rows": {}})
        def found(at):
            job = {"id": 5, "name": "suite (wharf-runs-queue-1)", "runner_name": "fixed-1", "conclusion": "success",
                   "created_at": "2026-12-15T12:00:00Z", "started_at": "2026-12-16T01:00:00Z"}
            return [dict(job, completed_at="2026-12-16T02:45:00Z" if at >= start + 14.75 * 3600 else None)]
        read = []
        for at in range(int(start), int(start) + 30 * 3600, 600):
            def listed(c, slug, queries, at=at):
                read.append(at)
                return found(at) if len(read) == 1 else []
            with patch.object(self.d, "windows", return_value=["created=x"]), patch.object(self.d, "jobs", listed), \
                    patch.object(self.d, "owner", return_value="fixed"):
                self.assertIsNone(self.collect(self.c, "acct-o/repo-x", self.doc, self.t, at, False))
        rows = self.m.read(self.t / "fit-rows.json")["rows"]
        self.assertEqual(rows["5"]["seconds"], 105 * 60)
        # The fit still judges seven whole days of what the store can hold.
        self.assertGreaterEqual(self.d.FIT_KEEP, self.d.FIT_LAG + 7 * 86400)

    def test_meter_toggle_during_a_desk_tick_is_no_drift(self):
        stub, state = self.stub_pools(), {}
        stub.pools["pool-rent-a"]["enabled"] = False   # the meter closed it after this tick read the file
        def keys(doc):
            out = self.d.notices(self.c, doc, list(stub.pools.values()), stub.controller, [], [], [], set(), state,
                                 {"complete_at": self.now}, self.now, stub.repo)
            return [n["key"] for n in out if n["key"].startswith("pool-drift:") and "rent-a" in n["key"]]
        self.assertEqual(keys(self.doc), [])
        after = copy.deepcopy(self.doc)
        next(p for p in after["pools"] if p["name"] == "rent-a").update(enabled=False, meter_disabled=True)
        self.assertEqual(keys(after), [])
        self.assertEqual(keys(self.doc), [])
        self.assertEqual(len(keys(self.doc)), 1)   # drift two ticks saw is filed, and stays filed
        self.assertEqual(len(keys(self.doc)), 1)

    def test_no_carrying_pool_leaves_unserved_to_the_queue_alarm(self):
        def unserved():
            queue = [{"id": 1, "labels": list(self.doc["share_labels"]), "created_at": "2026-12-15T11:59:58Z"}]
            out = self.d.notices(self.c, self.doc, None, None, [], queue,
                                 [self.doc["share_labels"]], set(), {}, {"complete_at": self.now}, self.now)
            return [n["key"] for n in out if n["key"].startswith("unserved:")]
        for p in self.doc["pools"]:
            p["enabled"] = False
        self.assertEqual(unserved(), [])   # before the first pool, runners outside GARM carry the share
        self.doc["pools"].append({"name": "other", "host": "fixed-host", "priority": 1, "max": 1, "min_idle": 0,
                                  "tags": ["elsewhere"], "flavor": "x", "image": "y"})
        self.assertEqual(len(unserved()), 1)

    def test_torn_fit_store_withholds_neither_alarms_nor_ping(self):
        stub, api = self.stub_pools(), Mock()
        api.instances.return_value = []
        Path(self.doc["money"]["floor_state"]).write_text("{}")
        (self.t / "fit-rows.json").write_text('{"through": ')
        with patch.object(self.d.time, "time", return_value=self.now), patch.object(self.c.common, "tool", return_value=Path("/x/deadman")), \
                patch.object(self.c, "runners_of", return_value=([], None)), \
                patch.object(self.d, "jobs", return_value=[]), patch.object(self.c, "garm_routed", return_value=([self.doc["share_labels"]], set())), \
                patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.d, "health"), patch.object(self.d, "metrics_token", return_value="m-tok"), \
                patch.object(self.m, "cloud", return_value=[]), patch.object(self.d, "deliver") as send, \
                patch.object(self.d, "collect", self.collect), \
                patch.object(self.d.subprocess, "run", return_value=Mock(returncode=0)) as run, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.d.tick(self.c, ".", self.doc, self.t, "desk", False, None), 0)
        self.assertEqual((send.call_count, run.call_count), (1, 1))
        self.assertIn("JSONDecodeError", self.m.read(self.t / "desk.json")["fit_why"])

    def test_reopening_a_duplicated_pool_keeps_the_meters_marks(self):
        stub = self.stub_pools()
        stub.pools["duplicate"] = dict(stub.pools["pool-rent-a"], id="duplicate", enabled=False)
        stub.pools["pool-rent-a"]["enabled"] = False
        doc = copy.deepcopy(self.doc)
        next(p for p in doc["pools"] if p["name"] == "rent-a").update(enabled=False, meter_disabled=True)
        self.path.write_text(json.dumps(doc))
        receipt, state = {"meter_closed": ["rent-a"]}, self.t / "meter.json"
        with patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), \
                patch.object(self.c, "garm_api", return_value=self.c.garm.Api(stub.url, "stub-jwt")), \
                patch.object(self.c.common, "unattended_caller", return_value=None), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(self.c.Refusal, "cannot reopen rent-a"):
                self.m.toggle(self.c, ".", self.path, doc, False, False, receipt, state)
        self.assertEqual(receipt["meter_closed"], ["rent-a"])
        row = next(p for p in json.loads(self.path.read_text())["pools"] if p["name"] == "rent-a")
        self.assertTrue(row["meter_disabled"])

    def meter_tick(self, now, slots, spent=0):
        """The real meter() over stubs, SLOTS free rented slots and SPENT already billed: its saved receipt."""
        self.doc["pools"][-1]["max"] = slots
        self.path.write_text(json.dumps(self.doc))
        stub, api = self.stub_pools(), Mock()
        api.instances.return_value = []
        self.m.save(self.t / "meter.json", {"prev": {"at": now}, "resources": {}, "ledger": [
            {"at": now, "from": now - 20, "seconds": 20, "usd": spent}]})
        with patch.object(self.m, "service"), patch.object(self.m.time, "time", return_value=now), \
                patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.c, "garm_api", return_value=api), \
                patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.c, "runners_of", return_value=([], None)), patch.object(self.c, "garm_plan"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 0)
        return self.m.read(self.t / "meter.json")

    def test_reservation_holds_against_the_ceiling_not_a_days_slice(self):
        first = self.m.epoch("2027-01-01T00:00:30Z")
        receipt = self.meter_tick(first, 26)
        self.assertGreater(self.m.admission(self.doc, []) * 1.5, receipt["limit"])   # more than the whole slice
        self.assertFalse(receipt["closed"])
        self.assertTrue(self.meter_tick(first, 26, spent=receipt["limit"])["closed"])   # the slice itself still closes
        self.assertEqual([p.name for p in self.t.glob("pools.json.bak-*")], [])   # the meter's mark, no backup
        self.assertEqual(self.m.read(self.m.last_good(self.path)), json.loads(self.path.read_text()))

    def test_partial_cloud_listing_is_unread(self):
        warned = Mock(returncode=0, stdout="[]", stderr="WARNING: Some requests did not succeed.\n - zone-a: timeout")
        with patch.object(self.m.subprocess, "run", return_value=warned) as run:
            with self.assertRaisesRegex(ValueError, "unread"):
                self.m.cloud("proj-a", "instances")
        self.assertEqual(run.call_args.kwargs["env"]["CLOUDSDK_COMPUTE_ALLOW_PARTIAL_ERROR"], "false")

    def test_a_slot_reserves_the_same_free_or_resident(self):
        prices = self.doc["money"]["usd_hour"]
        vm = {"id": "1", "name": "rent-a-one", "creationTimestamp": "2026-12-15T11:00:00Z", "status": "RUNNING",
              "machineType": "types/n4a-standard-2", "disks": [{"diskSizeGb": "127"}],
              "networkInterfaces": [{"accessConfigs": [{"natIP": "192.0.2.1"}]}]}
        def cloud(project, kind):
            return [vm] if project == "proj-a" and kind == "instances" else []
        with patch.object(self.m, "cloud", cloud), \
                patch.object(self.m.subprocess, "run", return_value=Mock(returncode=0, stdout="[]")):
            resources, vms = self.m.inventory(self.doc, self.now)
        self.assertAlmostEqual(self.m.tails(prices, resources, vms), self.m.slot_rate(prices, "n4a-standard-2", {}))

    def test_refused_pools_file_closes_rent_from_the_last_good_copy(self):
        stub = self.stub_pools()
        self.m.save(self.m.last_good(self.path), self.doc)
        self.m.save(self.t / "meter.json", {"ledger": [], "at": self.now})
        bad = copy.deepcopy(self.doc)
        bad["pools"][-1]["enable"] = False
        self.path.write_text(json.dumps(bad))
        live = (patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen),
                patch.object(self.c, "garm_api", return_value=self.c.garm.Api(stub.url, "stub-jwt")),
                patch.object(self.c.common, "unattended_caller", return_value=None),
                patch.object(self.m, "service"), contextlib.redirect_stdout(io.StringIO()))
        with live[0], live[1], live[2], live[3], live[4]:
            with self.assertRaisesRegex(self.c.Refusal, "enable"):
                self.c.garm_cmd(".", "meter", str(self.path), None, None, True)   # a dry run closes nothing
            self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
            with self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
                self.c.garm_cmd(".", "meter", str(self.path), None, None, False)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        self.assertTrue(stub.pools["pool-fixed"]["enabled"])
        receipt = self.m.read(self.t / "meter.json")
        self.assertEqual((receipt["meter_closed"], receipt["closed"]), (["rent-a"], True))
        self.assertEqual(json.loads(self.path.read_text()), bad)   # the edit is a person's: never written
        # Mended, the receipt's own closure is what the next open tick reopens.
        self.path.write_text(json.dumps(self.doc))
        with patch.object(self.c, "garm_plan") as plan:
            self.m.toggle(self.c, ".", self.path, self.doc, False, False, receipt, self.t / "meter.json")
        self.assertEqual(plan.call_args.kwargs["reopen"], {"rent-a"})
        # With no copy yet, the refusal says rent was not closed.
        self.m.last_good(self.path).unlink()
        self.path.write_text(json.dumps(bad))
        with self.assertRaisesRegex(self.c.Unreadable, "not closed"):
            self.c.garm_cmd(".", "meter", str(self.path), None, None, False)

    def test_arming_the_meter_pages_nobody_for_five_minutes(self):
        state = {}
        def silent(now, receipt):
            out = self.d.notices(self.c, self.doc, None, None, [], [], [], set(), state, receipt, now)
            return [n["body"] for n in out if n["key"] == "meter-silent"]
        self.assertEqual(silent(self.now, {}), [])
        self.assertEqual(silent(self.now + 299, {}), [])
        self.assertEqual(len(silent(self.now + 300, {"error": "rent reopening refused: x"})), 1)
        self.assertIn("reopening refused", silent(self.now + 300, {"error": "rent reopening refused: x"})[0])
        self.doc["money"]["armed"] = False
        self.assertEqual(silent(self.now + 400, {}), [])
        self.doc["money"]["armed"] = True   # re-armed over a day-old receipt
        self.assertEqual(silent(self.now + 86400, {"complete_at": self.now}), [])

    def test_a_pool_named_past_another_gets_its_samples(self):
        self.doc["pools"].append(dict(self.doc["pools"][-1], name="rent-a-spot"))
        self.assertEqual(self.d.owner(self.doc, "rent-a-spot-xyz"), "rent-a-spot")
        self.assertEqual(self.d.owner(self.doc, "rent-a-xyz"), "rent-a")

    def test_unread_meter_receipt_leaves_the_other_alarms(self):
        (self.t / "meter.json").write_text('{"spent": ')
        keys, _, held = self.desk_tick()
        self.assertIn(self.qkey(self.doc["share_labels"]), keys)
        self.assertIn("meter-silent", keys)
        self.assertIn("budget-80", held)

    def test_refused_reopening_says_so_in_the_receipt(self):
        with patch.object(self.m, "toggle", side_effect=self.c.Refusal("pending pool edits")):
            with self.assertRaises(self.c.Refusal):
                self.meter_tick(self.now, 1)
        receipt = self.m.read(self.t / "meter.json")
        self.assertFalse(receipt["closed"])   # the stub GARM's rent-a is on
        self.assertIn("rent reopening incomplete: pending pool edits", receipt["error"])

    # The fix round of 2026-12-22: the narrow review's four findings.
    @contextlib.contextmanager
    def timer(self, stub, host="fixed-host"):
        """The timer's own process on HOST over the stub GARM: no session marker, the real service() and garm_plan()."""
        clean = {k: v for k, v in os.environ.items() if k not in self.m.SESSION_MARKERS}
        with patch.dict(os.environ, clean, clear=True), patch.object(self.c.common, "unattended_caller", return_value=None), \
                patch.object(self.c.common, "host_name", return_value=host), patch.object(self.c, "slug", return_value="acct-o/repo-x"), \
                patch.object(self.c.garm.urllib.request, "urlopen", stub.urlopen), \
                patch.object(self.c, "garm_api", side_effect=lambda doc: self.c.garm.Api(stub.url, "stub-jwt")), \
                contextlib.redirect_stdout(io.StringIO()):
            yield

    def garm_tick(self, doc):
        self.path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        return self.c.garm_cmd(".", "meter", str(self.path), None, None, False)

    def test_disarmed_meter_drops_its_last_good_copy(self):
        for change in ({"armed": False}, {"host": "another-host"}):
            stub, off = self.stub_pools(), copy.deepcopy(self.doc)
            off["money"].update(change)
            typo = copy.deepcopy(off)
            typo["pools"][-1]["enable"] = False
            self.m.save(self.m.last_good(self.path), self.doc)
            with self.timer(stub):
                with patch.object(self.c.common, "unattended_caller", return_value="a session"), \
                        self.assertRaisesRegex(self.c.Refusal, "outside sessions"):
                    self.garm_tick(off)
                self.assertTrue(self.m.last_good(self.path).exists())   # a session writes nothing
                with self.assertRaisesRegex(self.c.Refusal, "money.armed"):
                    self.garm_tick(off)
                self.assertFalse(self.m.last_good(self.path).exists())
                with self.assertRaisesRegex(self.c.Unreadable, "not closed"):
                    self.garm_tick(typo)
            self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
            self.assertEqual(stub.writes, [])

    def test_disarmed_file_for_another_repository_closes_nothing(self):
        stub, off = self.stub_pools(), copy.deepcopy(self.doc)
        off["money"]["armed"], off["repository"] = False, "acct-o/repo-y"
        self.m.save(self.m.last_good(self.path), self.doc)
        with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "another repository"):
            self.garm_tick(off)
        self.assertEqual(stub.writes, [])

    def test_misspelled_repository_or_money_closes_rent(self):
        for change in ({"repository": "acct-o/repo-y"}, {"money": None}, {"money": []}):
            stub, bad = self.stub_pools(), dict(copy.deepcopy(self.doc), **change)
            self.m.save(self.m.last_good(self.path), self.doc)
            with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
                self.garm_tick(bad)
            self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
            self.assertTrue(stub.pools["pool-fixed"]["enabled"])
        # No `money` at all is the documented disarmed state, never a refused file.
        absent = {k: v for k, v in self.doc.items() if k != "money"}
        self.assertEqual(self.c.garm.validate(absent), [])
        stub = self.stub_pools()
        with self.timer(stub), self.assertRaisesRegex(self.c.Refusal, "money.armed"):
            self.garm_tick(absent)
        self.assertEqual(stub.writes, [])
        with self.timer(stub), self.assertRaisesRegex(self.c.Refusal, "another repository"):
            self.c.garm_cmd(".", "meter", str(self.write_repo("acct-o/repo-y")), None, None, True)   # a dry run
        self.assertEqual(stub.writes, [])

    def write_repo(self, name):
        self.path.write_text(json.dumps(dict(self.doc, repository=name)))
        return self.path

    def reopening(self, stub, names, plan=None, refusals=()):
        """A whole open tick over the rows NAMES the meter closed, its toggle() and garm_plan() real: the receipt."""
        for p in self.doc["pools"]:
            if p["name"] in names:
                p.update(enabled=False, meter_disabled=True)
        self.path.write_text(json.dumps(self.doc))
        self.m.save(self.t / "meter.json", {"prev": {"at": self.now}, "resources": {}, "ledger": [], "meter_closed": names})
        with self.timer(stub), patch.object(self.m.time, "time", return_value=self.now), \
                patch.object(self.m, "peer", return_value=self.b), patch.object(self.m, "inventory", return_value=({}, [])), \
                patch.object(self.c, "runners_of", return_value=([], None)), \
                patch.object(self.c, "garm_refusals", return_value=list(refusals)), \
                patch.object(self.c, "garm_plan", side_effect=plan or self.c.garm_plan):
            with self.assertRaises((self.c.Refusal, self.c.garm.PoolsError)):
                self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json")
        receipt = self.m.read(self.t / "meter.json")
        self.assertIn("rent reopening incomplete", receipt["error"])
        return receipt

    def test_reopening_garm_took_is_not_recorded_closed(self):
        stub, real = self.stub_pools(), self.c.garm_plan
        stub.pools["pool-rent-a"]["enabled"] = False
        def drained(*args, **kwargs):   # a drain edits the file between the tick's read and its mark
            real(*args, **kwargs)
            edited = self.m.read(self.path)
            edited["pools"][0]["max"] -= 1
            self.path.write_text(json.dumps(edited))
        receipt = self.reopening(stub, ["rent-a"], plan=drained)
        self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
        self.assertFalse(receipt["closed"])
        self.assertIn("changed since it was read", receipt["error"])

    def test_reopening_half_done_is_not_recorded_closed(self):
        self.doc["pools"][-1]["max"] = 3   # both within the host's quota
        self.doc["pools"].append(dict(copy.deepcopy(self.doc["pools"][-1]), name="rent-b"))
        stub = self.stub_pools()
        for name in ("pool-rent-a", "pool-rent-b"):
            stub.pools[name]["enabled"] = False
        stub.refuse = lambda b, create: "boom" if b["runner_prefix"] == "rent-b" else None
        receipt = self.reopening(stub, ["rent-a", "rent-b"])
        self.assertEqual([stub.pools["pool-" + n]["enabled"] for n in ("rent-a", "rent-b")], [True, False])
        self.assertFalse(receipt["closed"])

    def test_reopening_refused_before_any_write_is_recorded_closed(self):
        stub = self.stub_pools()
        stub.pools["pool-rent-a"]["enabled"] = False
        self.assertTrue(self.reopening(stub, ["rent-a"], refusals=["R2"])["closed"])
        self.assertEqual(stub.writes, [])

    def test_reopening_with_garm_unread_after_it_claims_no_closure(self):
        stub = self.stub_pools()
        stub.pools["pool-rent-a"]["enabled"] = False
        def gone(*args, **kwargs):
            stub.repo = {"id": "other", "owner": "acct-o", "name": "gone"}
            raise self.c.Refusal("GARM stopped answering")
        self.assertFalse(self.reopening(stub, ["rent-a"], plan=gone)["closed"])

    def test_damaged_last_good_copy_is_written_again(self):
        copy_path = self.m.last_good(self.path)
        for torn in ('{"repository": ', "[" * 200000):
            copy_path.write_text(torn)
            self.m.keep_last_good(self.path, self.doc)
            self.assertEqual(self.m.read(copy_path), self.doc)
        kept = copy_path.stat().st_ino
        self.m.keep_last_good(self.path, self.doc)
        self.assertEqual(copy_path.stat().st_ino, kept)   # an equal copy is left alone

    # The fix round's own review: its confirmed findings.
    def test_garm_outage_never_claims_an_operators_garm_alone_stop(self):
        stub = self.stub_pools()
        stub.pools["pool-rent-a"]["enabled"] = False   # the operator's; the file row says nothing
        def tick(down):
            down = {"side_effect": self.c.Unreadable("GARM restarting")} if down else {
                "side_effect": lambda doc: self.c.garm.Api(stub.url, "stub-jwt")}
            with self.timer(stub), patch.object(self.m.time, "time", return_value=self.now), \
                    patch.object(self.m, "peer", return_value=self.b), patch.object(self.m, "inventory", return_value=({}, [])), \
                    patch.object(self.c, "runners_of", return_value=([], None)), \
                    patch.object(self.c, "garm_refusals", return_value=[]), patch.object(self.c, "garm_api", **down):
                return self.m.meter(self.c, ".", self.m.read(self.path), self.path, self.t / "meter.json")
        self.assertEqual([tick(False), tick(True), tick(False)], [0, 3, 0])
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        self.assertEqual(stub.writes, [])

    def test_failed_ticks_name_their_own_cause_while_rent_is_off(self):
        stub = self.stub_pools()
        stub.pools["pool-rent-a"]["enabled"] = False
        old = {"at": self.now - 60, "ledger": [], "closed": True, "error": None, "complete_at": self.now - 60}
        self.m.save(self.t / "meter.json", old)
        for cause in ("cause A", "cause B"):
            with self.timer(stub), patch.object(self.m, "peer", return_value=self.b), \
                    patch.object(self.m, "inventory", side_effect=ValueError(cause)):
                self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 3)
            self.assertEqual(self.m.read(self.t / "meter.json"), dict(old, error="ValueError: " + cause))

    def test_a_checkout_that_does_not_read_closes_rent(self):
        def run(**slug):   # no copy is kept yet: the file this tick read is the one it closes from
            stub = self.stub_pools()
            with self.timer(stub), patch.object(self.c, "slug", **slug):
                with self.assertRaisesRegex(self.c.Unreadable, "rent closed from the pools file"):
                    self.garm_tick(self.doc)
            self.assertFalse(self.m.last_good(self.path).exists())
            return stub.pools["pool-rent-a"]["enabled"]
        self.assertFalse(run(side_effect=self.c.Refusal("needs GitHub: no GitHub origin")))
        self.assertFalse(run(side_effect=FileNotFoundError("git")))
        # No checkout at all, through main().
        for dry, code, enabled in ((True, 2, True), (False, 3, False)):
            stub, real, err = self.stub_pools(), self.c.slug, io.StringIO()
            with self.timer(stub), patch.object(self.c, "slug", real), contextlib.redirect_stderr(err), \
                    patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(self.t.parent)}):
                got = self.c.main([str(self.t), "--garm", "meter", "--pools", str(self.path)] + ["--dry-run"] * dry)
            self.assertEqual((got, stub.pools["pool-rent-a"]["enabled"]), (code, enabled), err.getvalue())
            self.assertIn("not in a git checkout", err.getvalue())
        # No git to start.
        stub, err = self.stub_pools(), io.StringIO()
        with self.timer(stub), patch.object(self.c, "slug", real), contextlib.redirect_stderr(err), \
                patch.object(self.c.subprocess, "run", side_effect=FileNotFoundError(2, "No such file", "git")):
            self.assertEqual(self.c.main([str(self.t), "--garm", "plan", "--pools", str(self.path)]), 2)
            self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
            self.assertEqual(self.c.main([str(self.t), "--garm", "meter", "--pools", str(self.path)]), 3)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        self.assertIn("git does not start", err.getvalue())

    def test_a_pools_file_nested_past_the_parser_closes_rent(self):
        stub = self.stub_pools()
        self.m.save(self.m.last_good(self.path), self.doc)
        with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
            self.garm_tick("[" * 200000)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_timers_judge_the_routing_main_carries(self):
        asked = []
        def routing(repo, ref=None, strict=False):
            asked.append(ref)
        with patch.object(self.c, "overflow_share", return_value=(self.doc["share_labels"], None)), \
                patch.object(self.c, "variable", return_value=(None, None)), \
                patch.object(self.c, "_read_ci_blob", return_value=(None, False)), \
                patch.object(self.c, "load_linux_routing", routing):
            for main, landed, refs in (("origin/main", True, ["origin/main"]), ("origin/main", False, [None, "origin/main"]),
                                       (None, True, [None])):
                asked.clear()
                with patch.object(self.c, "garm_main_ref", return_value=main):
                    self.c.garm_routed(".", "acct-o/repo-x", landed=landed)
                self.assertEqual(asked, refs)
        stub = self.stub_pools()
        stub.pools["pool-rent-a"]["enabled"] = False
        with self.timer(stub), patch.object(self.c, "garm_refusals", return_value=[]) as judged:
            self.c.garm_plan(".", self.doc, "acct-o/repo-x", write=True, budget="open", reopen={"rent-a"})
        self.assertTrue(judged.call_args.kwargs["landed"])
        self.assertTrue(stub.pools["pool-rent-a"]["enabled"])


    # Its second round's.
    def lossy(self, stub, readback=True):
        """GARM's API where each pool write is taken and its answer lost, and the read after it too without READBACK."""
        real = self.c.garm.Api(stub.url, "stub-jwt")
        api = Mock(wraps=real)
        def write(repo, change):
            real.write(repo, change)
            if not readback:
                api.repository.side_effect = self.c.garm.ApiError("timed out")
            raise self.c.garm.ApiError("timed out")
        api.write.side_effect = write
        return api

    def test_a_closure_whose_answer_was_lost_is_still_the_meters(self):
        for readback in (True, False):
            stub, receipt = self.stub_pools(), {}
            self.path.write_text(json.dumps(self.doc))
            api = self.lossy(stub, readback)
            with self.timer(stub), patch.object(self.c, "garm_api", side_effect=[self.c.Unreadable("GARM slow"), api]):
                with contextlib.nullcontext() if readback else self.assertRaises(self.c.Unreadable):
                    self.m.toggle(self.c, ".", self.path, self.doc, True, False, receipt, self.t / "meter.json")
            self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
            self.assertEqual(receipt["meter_closed"], ["rent-a"])
            self.assertTrue(self.m.read(self.path)["pools"][-1]["meter_disabled"])
        # The refused file's road keeps it in the receipt.
        stub = self.stub_pools()
        self.m.save(self.m.last_good(self.path), self.doc)
        (self.t / "meter.json").unlink()
        with self.timer(stub), patch.object(self.c, "garm_api", return_value=self.lossy(stub)), \
                self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
            self.garm_tick('{"torn')
        receipt = self.m.read(self.t / "meter.json")
        self.assertEqual((receipt["meter_closed"], receipt["closed"]), (["rent-a"], True))

    def test_full_disk_still_deletes_idle_runners(self):
        stub, api = self.stub_pools(), Mock()
        api.instances.side_effect = lambda pid: [{"name": "rent-a-idle"}] if pid == "pool-rent-a" else []
        runner = {"name": "rent-a-idle", "status": "online", "busy": False}
        with patch.object(self.m, "service"), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.c, "runners_of", return_value=([runner], None)), \
                patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_plan"), \
                patch.object(self.c, "garm_read", return_value=(stub.repo, list(stub.pools.values()), stub.controller)), \
                patch.object(self.m, "save", side_effect=OSError(28, "No space left on device")), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 3)
        api.call.assert_called_once_with("DELETE", "/instances/rent-a-idle")

    def test_failed_closure_is_not_recorded_closed(self):
        with self.timer(self.stub_pools()), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "inventory", side_effect=ValueError("cloud unread")), \
                patch.object(self.c, "garm_api", side_effect=self.c.Unreadable("GARM down")):
            self.assertEqual(self.m.meter(self.c, ".", self.doc, self.path, self.t / "meter.json"), 3)
        receipt = self.m.read(self.t / "meter.json")
        self.assertFalse(receipt["closed"])
        self.assertIn("cloud unread; rent closure incomplete: GARM down", receipt["error"])
        self.m.save(self.m.last_good(self.path), self.doc)
        with self.timer(self.stub_pools()), patch.object(self.c, "garm_api", side_effect=self.c.Unreadable("GARM down")), \
                self.assertRaisesRegex(self.c.Unreadable, "not closed"):
            self.garm_tick('{"torn')
        self.assertFalse(self.m.read(self.t / "meter.json")["closed"])

    def test_refused_pools_file_beside_a_nested_receipt_closes_rent(self):
        stub = self.stub_pools()
        self.m.save(self.m.last_good(self.path), self.doc)
        (self.t / "meter.json").write_text("[" * 200000)
        with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
            self.garm_tick('{"torn')
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_a_delete_stamped_after_the_tick_bills_the_whole_lifetime(self):
        row = {"name": "p/vm/9", "usd_per_hour": 1, "last_start": self.now - 3600, "last_stop": self.now + 5, "status": "TERMINATED"}
        state = self.m.account(self.b, {}, {"p/vm/9": row}, self.now, "2026-12-01")
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], self.now), 1, places=4)
        state = self.m.account(self.b, state, {"p/vm/9": row}, self.now + 60, "2026-12-01")
        self.assertAlmostEqual(self.b.month_spend(state["ledger"], self.now + 60), 3605 / 3600, places=4)

    def test_a_canary_is_never_the_fits_baseline(self):
        def rows(pool, failures, n):
            return [{"pool": pool, "suite": "s", "created": self.now - 3 * 86400, "seconds": 60,
                     "conclusion": "failure" if i < failures else "success"} for i in range(n)]
        self.doc["pools"].insert(0, dict(self.doc["pools"][0], name="canary", canary=True, priority=101))
        for enabled in (True, False):   # every pool is off before S9's first
            for p in self.doc["pools"]:
                p["enabled"] = enabled
            got = self.d.fit(self.doc, rows("fixed", 0, 20) + rows("slow", 20, 40), ["s"], self.now)
            self.assertTrue(next(r for r in got if r["pool"] == "slow" and "suite" in r)["bug"])

    def test_a_hovering_backlog_pages_once_and_closes_once(self):
        ask, state = Mock(), {}
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_open.return_value = (7, None)
        ask.issue_state.return_value = (True, None)
        n = {"key": "queue:a", "body": "b", "label": "stall", "loud": True}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            for i in range(40):
                self.d.deliver(self.c, [n] if i % 2 == 0 else [], state, False, self.t / "desk.json")
            self.assertEqual((ask.issue_open.call_count, ask.issue_state.call_count), (1, 0))
            for _ in range(self.d.QUEUE_CLEAR + 3):
                self.d.deliver(self.c, [], state, False, self.t / "desk.json")
        ask.issue_state.assert_called_once()
        self.assertEqual((state["sent"], state["clear"]), ({}, {}))

    def test_a_refused_close_comments_once(self):
        ask, state = Mock(), {"sent": {"meter-silent": 7}}
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_state.return_value = (False, "the closed: HTTP 502")
        ask.gh_api.side_effect = [(502, None, "HTTP 502"), (200, {}, None)]
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            for _ in range(2):
                with self.assertRaisesRegex(self.c.Unreadable, "HTTP 502"):
                    self.d.deliver(self.c, [], state, False, self.t / "desk.json")
                state = self.m.read(self.t / "desk.json")
            self.d.deliver(self.c, [], state, False, self.t / "desk.json")
        ask.issue_state.assert_called_once()
        self.assertEqual(ask.gh_api.call_args.args, ("PATCH", "/repos/example/logbook/issues/7", {"state": "closed"}))
        self.assertEqual((state["sent"], state["commented"]), ({}, {}))

    def test_weekly_fit_reads_no_runners_or_routing(self):
        self.m.save(self.t / "fit-rows.json", {"through": self.now - self.d.FIT_LAG, "rows": {}})
        with patch.object(self.c, "runners_of", return_value=(None, "HTTP 502")), \
                patch.object(self.c, "garm_routed", side_effect=self.c.Unreadable("variable unread")), \
                patch.object(self.c, "_read_ci_blob", return_value=(json.dumps({"suites": []}), True)), \
                patch.object(self.d.time, "time", return_value=self.now), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.d.tick(self.c, ".", self.doc, self.t, "fit", True, None), 0)

    def test_a_refused_alarm_keeps_the_outage_clock(self):
        for at in (self.now, self.now + 60):
            with patch.object(self.d.time, "time", return_value=at), patch.object(self.c, "runners_of", return_value=([], None)), \
                    patch.object(self.d, "jobs", return_value=[]), patch.object(self.c, "garm_routed", return_value=([self.doc["share_labels"]], set())), \
                    patch.object(self.c, "garm_api", side_effect=OSError("GARM down")), \
                    patch.object(self.d, "deliver", side_effect=self.c.Unreadable("CI alarm undelivered: HTTP 422")):
                with self.assertRaises(self.c.Unreadable):
                    self.d.tick(self.c, ".", self.doc, self.t, "desk", False, None)
            self.assertEqual(self.m.read(self.t / "desk.json")["garm_low"], self.now)

    # The second fix round of 2026-12-22: the seven left open after the capped loop.
    def test_a_closure_garm_refused_is_never_the_meters(self):
        for code, meters in ((401, None), (503, ["rent-a"])):   # a proxy's 503 may follow a write GARM took
            def refused(stub):
                real = self.c.garm.Api(stub.url, "stub-jwt")
                api = Mock(wraps=real)
                def write(repo, change):
                    api.repository.side_effect = self.c.garm.ApiError("timed out")
                    raise self.c.garm.ApiError("GARM PUT: HTTP %d" % code, code)
                api.write.side_effect = write
                return api
            stub, receipt = self.stub_pools(), {}
            self.path.write_text(json.dumps(self.doc))
            with self.timer(stub), patch.object(self.c, "garm_api", side_effect=[self.c.Unreadable("GARM slow"), refused(stub)]), \
                    self.assertRaises(self.c.Unreadable):
                self.m.toggle(self.c, ".", self.path, self.doc, True, False, receipt, self.t / "meter.json")
            self.assertEqual(receipt.get("meter_closed"), meters)
            self.assertEqual(self.m.read(self.path)["pools"][-1].get("meter_disabled"), True if meters else None)
            self.m.save(self.m.last_good(self.path), self.doc)
            (self.t / "meter.json").unlink(missing_ok=True)
            with self.timer(stub), patch.object(self.c, "garm_api", return_value=refused(stub)), \
                    self.assertRaisesRegex(self.c.Unreadable, "not closed"):
                self.garm_tick('{"torn')
            self.assertEqual(self.m.read(self.t / "meter.json").get("meter_closed"), meters)

    def test_an_http_refusal_carries_its_code(self):
        stub = self.stub_pools()
        stub.refuse = lambda b, create: "boom"
        with self.timer(stub):
            api = self.c.garm.Api(stub.url, "stub-jwt")
            with self.assertRaises(self.c.garm.ApiError) as e:
                api.call("PUT", "/pools/pool-rent-a", {"enabled": False})
            self.assertGreaterEqual(e.exception.code, 400)
        with patch.object(self.c.garm.urllib.request, "urlopen", side_effect=TimeoutError("timed out")), \
                self.assertRaises(self.c.garm.ApiError) as e:
            api.call("PUT", "/pools/pool-rent-a", {"enabled": False})
        self.assertIsNone(e.exception.code)

    def test_a_first_tick_with_no_state_dir_reopens_its_own_closure(self):
        self.doc["money"]["state_dir"] = str(self.t / "not" / "yet")
        stub = self.stub_pools()
        with self.timer(stub), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m.time, "time", return_value=self.now), \
                patch.object(self.m, "inventory", return_value=({}, [])), patch.object(self.c, "runners_of", return_value=([], None)), \
                patch.object(self.c, "garm_refusals", return_value=[]):
            with patch.object(self.c, "slug", side_effect=self.c.Refusal("no GitHub origin")), \
                    self.assertRaisesRegex(self.c.Unreadable, "rent closed from the pools file"):
                self.garm_tick(self.doc)
            self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
            self.assertEqual(self.garm_tick(self.doc), 0)
        self.assertTrue(stub.pools["pool-rent-a"]["enabled"])

    def test_a_file_in_hand_that_cannot_close_falls_back_to_the_last_good_copy(self):
        stub, bad = self.stub_pools(), dict(copy.deepcopy(self.doc), repository="acct-o/repo-z")
        self.assertEqual(self.c.garm.validate(bad), [])
        with self.timer(stub), patch.object(self.c, "slug", side_effect=self.c.Refusal("no GitHub origin")):
            with self.assertRaisesRegex(self.c.Unreadable, "not closed from the pools file: [^;]*$"):
                self.garm_tick(bad)
            self.m.save(self.m.last_good(self.path), dict(self.doc, repository="acct-o/repo-q"))
            with self.assertRaisesRegex(self.c.Unreadable, "not closed from the pools file.*not closed from the last good"):
                self.garm_tick(bad)
            self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
            self.m.save(self.m.last_good(self.path), self.doc)
            with self.assertRaisesRegex(self.c.Unreadable, "not closed from the pools file.*rent closed from the last good"):
                self.garm_tick(bad)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_a_file_in_hand_with_no_state_dir_closes_rent_itself(self):
        money = self.doc["money"]
        for bad in (dict(money, state_dir=None), {k: v for k, v in money.items() if k != "state_dir"}):
            stub = self.stub_pools()
            with self.timer(stub), patch.object(self.c, "slug", side_effect=self.c.Refusal("no GitHub origin")), \
                    self.assertRaisesRegex(self.c.Unreadable, "rent closed from the pools file"):
                self.garm_tick(dict(self.doc, money=bad))
            self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_a_disarmed_file_in_hand_never_falls_back_to_the_copy(self):
        stub, off = self.stub_pools(), copy.deepcopy(self.doc)
        off["money"]["armed"] = False
        self.m.save(self.m.last_good(self.path), self.doc)
        with self.timer(stub), patch.object(self.m, "forget_disarmed"), \
                patch.object(self.c, "slug", side_effect=self.c.Refusal("no GitHub origin")), \
                self.assertRaisesRegex(self.c.Unreadable, "money.armed"):
            self.garm_tick(off)   # even where the copy could not be dropped
        self.assertEqual(stub.writes, [])

    def test_a_null_in_garms_pool_list_still_records_the_cause(self):
        stub = self.stub_pools()
        with self.timer(stub), patch.object(self.m, "peer", return_value=self.b), \
                patch.object(self.m, "inventory", return_value=({}, [])), \
                patch.object(self.c, "garm_read", return_value=(stub.repo, [None], stub.controller)):
            self.assertEqual(self.garm_tick(self.doc), 3)
        receipt = self.m.read(self.t / "meter.json")
        self.assertFalse(receipt["closed"])
        self.assertIn("rent closure incomplete", receipt["error"])

    def test_the_fits_baseline_is_a_fixed_pool_with_samples(self):
        def rows(pool, failures, n):
            return [{"pool": pool, "suite": "s", "created": self.now - 3 * 86400, "seconds": 60,
                     "conclusion": "failure" if i < failures else "success"} for i in range(n)]
        self.doc["pools"][0].update(enabled=False, priority=100)
        self.doc["pools"].append(dict(self.doc["pools"][0], name="fixed-b", enabled=True, priority=90))
        self.assertEqual(self.c.garm.validate(self.doc), [])
        week = rows("fixed", 0, 20) + rows("slow", 20, 40)
        for more in ([], [dict(rows("fixed-b", 0, 1)[0], suite="t")]):   # a first sample of another suite changes nothing
            got = self.d.fit(self.doc, week + more, ["s"], self.now)
            self.assertTrue(next(r for r in got if r["pool"] == "slow" and r.get("suite") == "s")["bug"])

    def test_a_returning_backlogs_reset_outlives_a_refused_delivery(self):
        ask, desk = Mock(), self.t / "desk.json"
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_open.return_value = (9, None)
        self.m.save(desk, {"clear": {"queue:a": self.d.QUEUE_CLEAR - 1}, "sent": {"meter-silent": 7, "queue:a": 8}})
        queue = {"key": "queue:a", "body": "b", "label": "stall", "loud": True}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            ask.issue_state.return_value = (False, "the comment: HTTP 502")
            with self.assertRaisesRegex(self.c.Unreadable, "HTTP 502"):
                self.d.deliver(self.c, [queue], self.m.read(desk), False, desk)
            ask.issue_state.return_value = (True, None)
            for pending in ([], [queue]):
                self.d.deliver(self.c, pending, self.m.read(desk), False, desk)
        ask.issue_open.assert_not_called()
        self.assertEqual(self.m.read(desk)["sent"], {"queue:a": 8})

    def test_unseen_storage_is_billed_past_the_tick_as_its_vm_is(self):
        def run(now):
            found = {"p/vm/9": dict(vm, name="p/vm/9", usd_per_hour=1)}
            if "p/vm/9" not in state.get("resources", {}):   # as inventory() has it: once, for a VM never held
                found["p/unseen-storage/9"] = dict(vm, name="p/unseen-storage/9", usd_per_hour=.5)
            return self.m.account(self.b, state, found, now, "2026-12-01")
        vm, state = {"last_start": self.now - 3600, "last_stop": self.now + 40, "status": "TERMINATED"}, {}
        for at in (0, 60, 120):
            state = run(self.now + at)
        spent = {}
        for r in state["ledger"]:
            spent[r["vm"]] = spent.get(r["vm"], 0) + r["usd"]
        self.assertAlmostEqual(spent["p/vm/9"], 3640 / 3600, places=4)
        self.assertAlmostEqual(spent["p/unseen-storage/9"], .5 * 3640 / 3600, places=4)

    # That round's own review: its confirmed findings.
    def test_a_refused_closure_takes_its_file_mark_back(self):
        stub = self.stub_pools()
        def tick(now, **cloud):
            with patch.object(self.m, "peer", return_value=self.b), patch.object(self.m.time, "time", return_value=now), \
                    patch.object(self.m, "inventory", **cloud), patch.object(self.c, "runners_of", return_value=([], None)), \
                    patch.object(self.c, "garm_refusals", return_value=[]):
                return self.m.meter(self.c, ".", self.m.read(self.path), self.path, self.t / "meter.json")
        with self.timer(stub):
            stub.refuse = lambda b, create: "no"
            self.assertEqual(tick(self.now, side_effect=ValueError("cloud unread")), 3)
            self.assertEqual(self.m.read(self.path), self.doc)
            self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
            stub.refuse = lambda b, create: None
            stub.pools["pool-rent-a"]["enabled"] = False   # the operator's stop, in GARM alone
            self.assertEqual(tick(self.now + 60, return_value=({}, [])), 0)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_a_meters_closure_raises_no_carrier_alarm(self):
        rent = self.doc["pools"][-1]
        routed = [sorted(set(self.doc["share_labels"]) | {"linux-rent"})]
        rent["tags"] = routed[0]
        def carriers():
            out = self.d.notices(self.c, self.doc, None, None, [], [], routed, set(), {}, {}, self.now)
            return [n["key"] for n in out if n["key"].startswith("carrier:R2")]
        self.assertEqual(carriers(), [])
        rent.update(enabled=False, meter_disabled=True)
        self.assertEqual(carriers(), [])
        rent["meter_disabled"] = False   # an operator's stop is nobody's to reopen
        self.assertEqual(len(carriers()), 1)

    def test_a_malformed_pool_row_is_a_garm_outage(self):
        for odd in ([None], [{"runner_prefix": "rent-a"}]):
            (self.t / "desk.json").unlink(missing_ok=True)
            keys, state, _ = self.desk_tick(pools=odd)
            self.assertIn(self.qkey(self.doc["share_labels"]), keys)
            self.assertEqual(state["garm_low"], self.now)

    def test_a_lost_floor_read_alarms_after_five_minutes(self):
        def tick(at, floor):
            keys, state, held = self.desk_tick(floor=floor, at=at)
            self.m.save(self.t / "desk.json", state)   # the helper's tick is a dry one
            return "floor-stale" in keys, "floor-stale" in held
        self.assertEqual(tick(0, None), (False, True))   # held: an open alarm is not recovered by a missing read
        self.assertEqual(tick(60, "{}"), (False, False))
        self.assertEqual([tick(at, None)[0] for at in (120, 419, 420, 480)], [False, False, True, True])

    def test_an_outage_over_the_months_end_bills_no_deleted_vm_into_the_new_one(self):
        def stamp(at):
            return dt.datetime.fromtimestamp(at, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        made, gone = self.m.epoch("2026-11-30T21:00:00Z"), self.m.epoch("2026-11-30T22:05:00Z")
        state = {}
        for now in (self.m.epoch("2026-11-30T22:00:00Z"), self.m.epoch("2026-12-02T22:00:00Z")):
            def cloud(project, kind):
                return [{"id": "7", "name": "rent-a-7", "creationTimestamp": stamp(made), "status": "RUNNING",
                         "machineType": "types/n4a-standard-2"}] if (kind, project) == ("instances", "proj-a") and now < gone else []
            def audit(args, **kwargs):
                since = self.m.epoch(args[3].split('timestamp>="')[1].split('"')[0])
                rows = [{"timestamp": stamp(at), "resource": {"labels": {"instance_id": "7"}},
                         "protoPayload": {"methodName": "v1.compute.instances." + verb}}
                        for verb, at in (("insert", made), ("delete", gone)) if since <= at <= now]
                return Mock(returncode=0, stdout=json.dumps(rows if "proj-a" in args else []), stderr="")
            with patch.object(self.m, "cloud", cloud), patch.object(self.m.subprocess, "run", side_effect=audit):
                found, _ = self.m.inventory(self.doc, now, state.get("resources", {}), state.get("at"))
            state = self.m.account(self.b, state, found, now, "2026-12-01")
        december = [r for r in state["ledger"] if "/vm/" in r["vm"] and r["from"] + r["seconds"] > self.m.start_of(now, month=True)]
        self.assertEqual(december, [])

    # Its second round's, the cap's.
    def whole_tick(self, stub, now, doc=None, runners=None, cloud=None, inventory=None):
        """meter() over the stub GARM with its real toggle() and garm_plan(): the exit code, or the refusal raised."""
        found = {"side_effect": ValueError(cloud)} if cloud else {"side_effect": inventory or (lambda *a, **k: ({}, []))}
        with self.timer(stub), patch.object(self.m, "peer", return_value=self.b), patch.object(self.m.time, "time", return_value=now), \
                patch.object(self.m, "inventory", **found), patch.object(self.c, "garm_refusals", return_value=[]), \
                patch.object(self.c, "runners_of", side_effect=runners or (lambda *a, **k: ([], None))):
            try:
                return self.m.meter(self.c, ".", doc or self.m.read(self.path), self.path, self.t / "meter.json")
            except (self.c.Refusal, self.c.Unreadable) as e:
                return str(e)

    def test_a_stop_made_during_a_closing_tick_is_the_operators(self):
        stub = self.stub_pools()
        def runners(*args, **kwargs):   # after the tick's GARM read, before its closure
            stub.pools["pool-rent-a"]["enabled"] = False
            return [], None
        with patch.object(self.m, "allowance", return_value=0):
            self.assertEqual(self.whole_tick(stub, self.now, runners=runners), 0)
        self.assertEqual(self.m.read(self.path), self.doc)
        self.assertEqual(self.whole_tick(stub, self.now + 86400), 0)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_a_reopening_taken_in_part_gives_up_its_claim_on_the_pool_that_is_on(self):
        self.doc["pools"][-1]["max"] = 3   # both within the host's quota
        self.doc["pools"].append(dict(copy.deepcopy(self.doc["pools"][-1]), name="rent-b"))
        stub = self.stub_pools()
        for p in self.doc["pools"][-2:]:
            p.update(enabled=False, meter_disabled=True)
            stub.pools["pool-" + p["name"]]["enabled"] = False
        self.path.write_text(json.dumps(self.doc))
        self.m.save(self.t / "meter.json", {"meter_closed": ["rent-a", "rent-b"]})
        stub.refuse = lambda b, create: "no" if b["runner_prefix"] == "rent-b" else None
        def tick(at):
            self.assertIn("HTTP", self.whole_tick(stub, self.now + at))
            return [stub.pools["pool-" + n]["enabled"] for n in ("rent-a", "rent-b")]
        self.assertEqual(tick(0), [True, False])
        self.assertEqual(self.m.read(self.t / "meter.json")["meter_closed"], ["rent-b"])
        self.assertEqual([p.get("meter_disabled") for p in self.m.read(self.path)["pools"][-2:]], [False, True])
        stub.pools["pool-rent-a"]["enabled"] = False   # the operator's
        self.assertEqual(tick(60), [False, False])

    def test_a_reopening_whose_answer_was_lost_gives_up_its_claim(self):
        self.doc["pools"][-1].update(enabled=False, meter_disabled=True)
        self.path.write_text(json.dumps(self.doc))
        stub, receipt = self.stub_pools(), {"meter_closed": ["rent-a"]}
        stub.pools["pool-rent-a"]["enabled"] = False
        api = self.lossy(stub)
        with self.timer(stub), patch.object(self.c, "garm_api", return_value=api), patch.object(self.c, "garm_refusals", return_value=[]), \
                self.assertRaisesRegex(self.c.Refusal, "timed out"):
            self.m.toggle(self.c, ".", self.path, self.doc, False, False, receipt, self.t / "meter.json")
        self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
        self.assertEqual(receipt["meter_closed"], [])
        self.assertFalse(self.m.read(self.path)["pools"][-1]["meter_disabled"])

    def test_an_open_tick_leaves_a_pool_applied_during_its_reads(self):
        whole = copy.deepcopy(self.doc)
        whole["pools"][-1]["enabled"] = True
        for stale in ("a stopped row", "no row"):
            stub, old = self.stub_pools(), copy.deepcopy(whole)
            (self.t / "meter.json").unlink(missing_ok=True)
            if stale == "no row":
                del old["pools"][-1]
            else:
                old["pools"][-1]["enabled"] = False
            applied, seen = stub.pools.pop("pool-rent-a"), []
            self.path.write_text(json.dumps(old))
            def runners(*args, **kwargs):   # the operator's edit and its apply
                self.path.write_text(json.dumps(whole))
                stub.pools["pool-rent-a"] = applied
                seen.append(1)
                return [], None
            self.assertIn("changed since it was read", self.whole_tick(stub, self.now, doc=old, runners=runners))
            self.assertEqual((len(seen), stub.writes), (1, []))
            self.assertEqual(self.whole_tick(stub, self.now + 60), 0)
            self.assertTrue(stub.pools["pool-rent-a"]["enabled"])

    def test_a_closing_tick_closes_whatever_the_file_became(self):
        stub, old = self.stub_pools(), self.m.read(self.path)
        def runners(*args, **kwargs):
            self.path.write_text(json.dumps(dict(self.doc, repository="acct-o/repo-y")))
            return [], None
        with patch.object(self.m, "allowance", return_value=0):
            self.whole_tick(stub, self.now, doc=old, runners=runners)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_a_renamed_provider_never_makes_the_fixed_pool_rent(self):
        stub = self.stub_pools()
        self.doc["providers"]["incus-main"] = self.doc["providers"].pop("incus-fixed")
        self.doc["hosts"]["fixed-host"]["provider"] = "incus-main"
        self.assertEqual(self.c.garm.validate(self.doc), [])
        self.path.write_text(json.dumps(self.doc))
        self.assertEqual(self.whole_tick(stub, self.now, cloud="cloud unread"), 3)
        self.assertEqual([stub.pools["pool-" + n]["enabled"] for n in ("fixed", "rent-a")], [True, False])
        moved = dict(stub.pools["pool-fixed"], provider_name="gcp-a")   # its prefix on a rented host's provider does rent
        self.assertEqual(self.m.rented_live(self.doc, [moved]), [moved])

    def test_last_months_bill_raises_no_budget_alarm(self):
        def budget(at):
            out = self.d.notices(self.c, self.doc, None, None, [], [], [], set(), {}, {"at": at, "spent": 85}, self.now)
            return "budget-80" in {n["key"] for n in out}
        self.assertFalse(budget(self.m.epoch("2026-11-30T23:59:00Z")))
        self.assertTrue(budget(self.m.epoch("2026-12-01T00:00:30Z")))

    def test_an_open_tick_beside_a_stopped_row_garm_lacks_is_whole(self):
        self.doc["pools"][-1].update(enabled=False, max=3)
        stub = self.stub_pools()
        stub.pools["pool-rent-a"]["enabled"] = True   # the file's stop is not applied yet
        self.doc["pools"].append(dict(copy.deepcopy(self.doc["pools"][-1]), name="rent-b"))
        self.path.write_text(json.dumps(self.doc))
        self.assertEqual(self.c.garm.validate(self.doc), [])
        self.assertEqual(self.whole_tick(stub, self.now), 0)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_a_run_that_changes_status_between_listings_keeps_its_jobs(self):
        status, asked = ["in_progress"], []
        def gh_read(path):
            if "/jobs" in path:
                asked.append(path)
                return True, {"jobs": [{"id": 51, "status": "queued"}], "total_count": 1}
            want = path.split("status=")[1].split("&")[0]
            rows = [{"id": 5}] if want == status[0] else []
            if want == "queued":
                status[0] = "queued"
            return True, {"workflow_runs": rows, "total_count": len(rows)}
        with patch.object(self.c, "gh_read", side_effect=gh_read):
            self.assertEqual([j["id"] for j in self.d.jobs(self.c, "acct-o/repo-x")], [51])
            self.assertEqual([j["id"] for j in self.d.jobs(self.c, "acct-o/repo-x")], [51])
        self.assertEqual(len(asked), 2)   # a run listed twice is read once

    def test_an_open_run_list_short_of_its_count_reads_whole(self):
        def read(*answers):
            with patch.object(self.c, "gh_read", side_effect=list(answers)) as gh:
                return [r["id"] for r in self.d.open_runs(self.c, "runs?status=queued")], gh.call_count
        def page(a, b, total):
            return True, {"workflow_runs": [{"id": i} for i in range(a, b)], "total_count": total}
        self.assertEqual(read(page(1, 26, 26)), (list(range(1, 26)), 1))
        # The count moves between pages, and a run that slid onto the next page is one run.
        self.assertEqual(read(page(1, 101, 130), page(100, 129, 131)), (list(range(1, 129)), 2))
        # A full page whose count says no more is still followed.
        self.assertEqual(read(page(1, 101, 100), page(101, 103, 102)), (list(range(1, 103)), 2))
        for bad in ((False, {}), (True, {"workflow_runs": [{}], "total_count": 1}), (True, {"workflow_runs": []}),
                    page(1, 101, 1001)):
            with self.subTest(bad=str(bad)[:60]), self.assertRaises(self.c.Unreadable):
                read(bad)
        with self.assertRaises(self.c.Unreadable):
            read(page(1, 101, 130), (False, {}))
        # jobs() reads its open runs so, and still refuses a jobs list short of its count.
        def gh_read(path):
            if "/jobs" in path:
                return True, {"jobs": [{"id": 51}], "total_count": want}
            return True, {"workflow_runs": [{"id": 5}], "total_count": 2}
        with patch.object(self.c, "gh_read", side_effect=gh_read):
            want = 1
            self.assertEqual([j["id"] for j in self.d.jobs(self.c, "acct-o/repo-x")], [51])
            want = 2
            with self.assertRaises(self.c.Unreadable):
                self.d.jobs(self.c, "acct-o/repo-x")

    # The third fix round's, 2026-12-23.
    def test_a_reopening_garm_took_gives_up_its_claim_when_garm_goes_silent(self):
        stub = self.stub_pools()
        self.assertEqual(self.whole_tick(stub, self.now, cloud="cloud unread"), 3)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        real, reads = self.c.garm_read, []
        def read(api, doc):   # the tick's read and the reopening's own answer; nothing after the PUT does
            reads.append(1)
            if len(reads) > 2:
                raise self.c.Unreadable("read-back lost")
            return real(api, doc)
        with patch.object(self.c, "garm_read", side_effect=read):
            self.assertIn("read-back lost", self.whole_tick(stub, self.now + 60))
        self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
        self.assertEqual(self.m.read(self.t / "meter.json")["meter_closed"], [])
        self.assertFalse(self.m.read(self.path)["pools"][-1]["meter_disabled"])
        stub.pools["pool-rent-a"]["enabled"] = False   # the operator's
        self.assertEqual(self.whole_tick(stub, self.now + 120), 0)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_an_odd_row_after_a_reopening_strands_no_claim(self):
        self.doc["pools"][-1].update(enabled=False, meter_disabled=True)
        self.path.write_text(json.dumps(self.doc))
        stub, receipt = self.stub_pools(), {"meter_closed": ["rent-a"]}
        stub.pools["pool-rent-a"]["enabled"] = False
        real = self.c.garm_read
        def read(api, doc):
            got = real(api, doc)
            return (got[0], got[1] + [None], got[2]) if stub.pools["pool-rent-a"]["enabled"] else got
        with self.timer(stub), patch.object(self.c, "garm_refusals", return_value=[]), \
                patch.object(self.c, "garm_read", side_effect=read), self.assertRaises(AttributeError):
            self.m.toggle(self.c, ".", self.path, self.doc, False, False, receipt, self.t / "meter.json")
        self.assertTrue(stub.pools["pool-rent-a"]["enabled"])
        self.assertEqual((receipt["meter_closed"], self.m.read(self.path)["pools"][-1]["meter_disabled"]), ([], False))

    def test_a_closure_needs_only_the_pool_list(self):
        for path in ("/controller", "/pools/pool-rent-a", "/pools/pool-slow"):
            stub, call = self.stub_pools(), self.c.garm.Api.call
            (self.t / "meter.json").unlink(missing_ok=True)
            self.path.write_text(json.dumps(self.doc))
            def refused(api, method, at, *args, **kwargs):
                if (method, at) == ("GET", path):
                    raise self.c.garm.ApiError("GARM GET %s: HTTP 500" % at, 500)
                return call(api, method, at, *args, **kwargs)
            with patch.object(self.c.garm.Api, "call", refused):
                self.assertEqual(self.whole_tick(stub, self.now, cloud="cloud unread"), 3)
            self.assertEqual([stub.pools["pool-" + n]["enabled"] for n in ("fixed", "rent-a")], [True, False], path)
            receipt = self.m.read(self.t / "meter.json")   # its read-back needs no more: no closure that worked reads failed
            self.assertEqual((receipt["meter_closed"], receipt["closed"]), (["rent-a"], True), path)
            self.assertNotIn("incomplete", receipt["error"])
            self.assertEqual(self.whole_tick(stub, self.now + 60), 0)
            self.assertTrue(stub.pools["pool-rent-a"]["enabled"])

    def add_fixed_b(self, stub, broken=False):
        """An operator's new fixed pool on a new provider, in the file and applied to GARM."""
        doc = self.m.read(self.path)
        doc["providers"]["incus-b"] = dict(copy.deepcopy(doc["providers"]["incus-fixed"]), url="https://fixed-b.example:8443")
        doc["hosts"]["fixed-b"] = dict(copy.deepcopy(doc["hosts"]["fixed-host"]), provider="incus-b")
        doc["pools"].append(dict(copy.deepcopy(doc["pools"][0]), name="fixed-b", host="fixed-b"))
        self.assertEqual(self.c.garm.validate(doc), [])
        row = next(ch for ch in self.c.garm.plan(doc, [], {"id": "repo-1"}, stub.controller) if ch["name"] == "fixed-b")
        stub.pools["pool-fixed-b"] = dict(row["params"], id="pool-fixed-b", enabled=True)
        if broken:
            doc["pools"][0]["enable"] = True
        self.path.write_text(json.dumps(doc))

    def test_a_fixed_pool_applied_during_a_tick_is_no_rent(self):
        original = self.path.read_text()
        for closing in (False, True):
            self.path.write_text(original)
            (self.t / "meter.json").unlink(missing_ok=True)
            stub, old = self.stub_pools(), self.m.read(self.path)
            stub.instances["pool-fixed-b"] = [{"id": "i9", "name": "fixed-b-idle"}]
            def inventory(*args, **kwargs):   # before the tick's GARM read
                if not closing:
                    self.add_fixed_b(stub)
                return {}, []
            def runners(*args, **kwargs):     # after it
                if closing:
                    self.add_fixed_b(stub)
                return [{"name": "fixed-b-idle", "status": "online", "busy": False}], None
            with patch.object(self.m, "allowance", **({"return_value": 0} if closing else {"wraps": self.m.allowance})):
                got = self.whole_tick(stub, self.now, doc=old, runners=runners, inventory=inventory)
            self.assertTrue(stub.pools["pool-fixed-b"]["enabled"], closing)
            self.assertEqual(stub.pools["pool-rent-a"]["enabled"], not closing)
            self.assertEqual(len(stub.instances["pool-fixed-b"]), 1)
            receipt = self.m.read(self.t / "meter.json")
            self.assertIn("changed since it was read", receipt["error"])   # the edit is judged whole by the next tick
            self.assertEqual((got == 3, receipt.get("meter_closed", [])), (closing, ["rent-a"] if closing else []))
            self.assertEqual(self.whole_tick(stub, self.now + 86400), 0)
            self.assertEqual([p["enabled"] for p in stub.pools.values() if p["runner_prefix"] != "slow"], [True] * 3)

    def test_a_refused_file_still_names_its_new_fixed_pool(self):
        stub = self.stub_pools()
        self.m.save(self.m.last_good(self.path), self.doc)
        self.add_fixed_b(stub, broken=True)
        with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
            self.garm_tick(self.path.read_text())
        self.assertEqual([stub.pools["pool-" + n]["enabled"] for n in ("fixed", "fixed-b", "rent-a")], [True, True, False])
        # One that does not parse names nothing: what the copy does not know is rent.
        with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
            self.garm_tick('{"torn')
        self.assertEqual([stub.pools["pool-" + n]["enabled"] for n in ("fixed", "fixed-b")], [True, False])

    def test_a_slip_in_a_new_fixed_hosts_provider_row_keeps_its_pool_on(self):
        original = self.path.read_text()
        def misspelled(doc):
            doc["providers"]["incus-b"]["kind"] = "incsu"
        def renamed(doc):
            doc["providers"]["incus-c"] = doc["providers"].pop("incus-b")
        def section(doc):
            doc["provders"] = doc.pop("providers")
        for slip in (misspelled, renamed, section):
            self.path.write_text(original)
            stub = self.stub_pools()
            self.m.save(self.m.last_good(self.path), self.doc)   # older than fixed-b
            self.add_fixed_b(stub)
            doc = self.m.read(self.path)
            slip(doc)
            with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
                self.garm_tick(doc)
            self.assertEqual([stub.pools["pool-" + n]["enabled"] for n in ("fixed", "fixed-b", "rent-a")],
                             [True, True, False], slip.__name__)

    def test_a_rented_host_called_fixed_still_closes(self):
        stub = self.stub_pools()
        self.m.save(self.m.last_good(self.path), self.doc)   # older than gcp-b
        doc = self.m.read(self.path)
        doc["providers"]["gcp-b"] = dict(copy.deepcopy(doc["providers"]["gcp-a"]), project_id="proj-b")
        rented = next(h for h in doc["hosts"].values() if h["class"] == "rented")
        doc["hosts"]["host-b"] = dict(copy.deepcopy(rented), provider="gcp-b", **{"class": "fixed"})
        doc["pools"].append(dict(copy.deepcopy(doc["pools"][-1]), name="rent-b", host="host-b"))
        stub.pools["pool-rent-b"] = dict(stub.pools["pool-rent-a"], id="pool-rent-b", runner_prefix="rent-b", provider_name="gcp-b")
        with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
            self.garm_tick(doc)
        self.assertEqual([stub.pools["pool-" + n]["enabled"] for n in ("fixed", "rent-a", "rent-b")], [True, False, False])

    def test_the_files_new_rows_never_turn_rent_fixed(self):
        rent = {"runner_prefix": "left-behind", "provider_name": "gcp-a", "enabled": True}
        doc = self.m.read(self.path)
        doc["providers"]["new"] = doc["providers"]["incus-fixed"]
        for host in ({"class": "fixed", "provider": "gcp-a"}, {"class": "rented", "provider": "new"}, {"class": "fixed"}, None):
            self.path.write_text(json.dumps(dict(doc, hosts=dict(doc["hosts"], odd=host),
                                                 pools=doc["pools"] + [{"name": "left-behind", "host": "odd"}, 3, {"host": []}])))
            unknown = dict(rent, provider_name="new")
            self.assertEqual(self.m.rented_now(doc, [rent, unknown], self.path), [rent, unknown], host)
        both = dict(doc["hosts"], odd={"class": "fixed", "provider": "new"}, more={"class": "rented", "provider": "new"})
        self.path.write_text(json.dumps(dict(doc, hosts=both)))
        self.assertEqual(self.m.rented_now(doc, [unknown], self.path), [unknown])
        for text in ("[]", "{}", "[" * 200000, '{"hosts": [], "pools": 3}'):
            self.path.write_text(text)
            self.assertEqual(self.m.rented_now(doc, [rent], self.path), [rent])
        self.assertEqual(self.m.rented_now(doc, [rent], None), [rent])

    def test_a_flickering_idle_carrier_opens_one_issue(self):
        labels = list(self.doc["share_labels"])
        queue = [{"id": 1, "labels": labels, "created_at": "2026-12-15T11:50:00Z"}]
        ask, state = Mock(), {}
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_open.return_value = (7, None)
        ask.issue_state.return_value = (True, None)
        def tick(idle):
            runner = {"name": "extra", "status": "online", "busy": not idle, "labels": [{"name": t} for t in labels]}
            out = self.d.notices(self.c, self.doc, None, None, [runner], queue, [labels], set(), state, {"complete_at": self.now}, self.now)
            self.d.deliver(self.c, [n for n in out if n["key"].startswith("idle:")], state, False, self.t / "desk.json")
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            for idle in (1, 0, 1, 0, 0, 1, 0):
                tick(idle)
            ask.issue_open.assert_not_called()
            for idle in (1, 1, 0, 1, 1, 0, 0, 1, 1):
                tick(idle)
            self.assertEqual((ask.issue_open.call_count, ask.issue_state.call_count), (1, 0))
            for i in range(2 * self.d.QUEUE_CLEAR):
                tick(i % 2)   # still seen, if never twice in a row: not cleared
            ask.issue_state.assert_not_called()
            for _ in range(self.d.QUEUE_CLEAR):
                tick(0)
        ask.issue_state.assert_called_once()

    # The fourth fix round's, 2026-12-23: GARM says what a provider is, before any file.
    def garm_says(self, stub):
        """STUB's provider list as GARM's running config has it: the pools file last applied, self.doc."""
        stub.providers = {name: pv["kind"] for name, pv in self.doc["providers"].items()}
        return stub

    def on(self, stub):
        return {p["runner_prefix"]: p["enabled"] for p in stub.pools.values() if p["runner_prefix"] != "slow"}

    def test_an_edit_not_applied_yet_takes_no_fixed_pool_down(self):
        doc = copy.deepcopy(self.doc)   # the fixed host replaced: its provider, host and pool rows all renamed
        doc["providers"]["incus-b"] = dict(doc["providers"].pop("incus-fixed"), url="https://fixed-b.example:8443")
        doc["hosts"]["fixed-b"] = dict(doc["hosts"].pop("fixed-host"), provider="incus-b")
        doc["pools"][0].update(name="fixed-b", host="fixed-b")
        for o in doc.get("outside_garm", []):
            o["pool"] = "fixed-b" if o["pool"] == "fixed" else o["pool"]
        self.assertEqual(self.c.garm.validate(doc), [])
        self.path.write_text(json.dumps(doc))
        for limit in (None, 0):   # an open tick, then a closing one
            stub = self.garm_says(self.stub_pools())
            stub.instances["pool-fixed"] = [{"id": "i1", "name": "fixed-1"}]
            (self.t / "meter.json").unlink(missing_ok=True)
            idle = [{"name": "fixed-1", "status": "online", "busy": False}]
            with patch.object(self.m, "allowance", **({"wraps": self.m.allowance} if limit is None else {"return_value": limit})):
                self.assertEqual(self.whole_tick(stub, self.now, runners=lambda *a, **k: (idle, None)), 0)
            self.assertEqual(self.on(stub), {"fixed": True, "rent-a": limit is None})
            self.assertEqual(len(stub.instances["pool-fixed"]), 1)

    def test_a_slip_in_a_new_fixed_hosts_own_row_keeps_its_pool_on(self):
        original = self.path.read_text()
        for where, old, new in (("fixed-b", "class", "clas"), ("fixed-b", "provider", "provder"), (None, "hosts", "host"),
                                (None, "pools", "pool")):
            self.path.write_text(original)
            stub = self.stub_pools()
            self.m.save(self.m.last_good(self.path), self.doc)
            self.add_fixed_b(stub)
            doc = self.m.read(self.path)
            stub.providers = {name: pv["kind"] for name, pv in doc["providers"].items()}   # applied
            row = doc["hosts"][where] if where else doc
            row[new] = row.pop(old)
            with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
                self.garm_tick(doc)
            self.assertEqual(self.on(stub), {"fixed": True, "fixed-b": True, "rent-a": False}, new)

    def test_a_cloud_pool_on_a_fixed_hosts_row_still_closes(self):
        stub = self.stub_pools()
        self.m.save(self.m.last_good(self.path), self.doc)   # older than gcp-b
        doc = self.m.read(self.path)
        doc["providers"]["gcp-b"] = dict(copy.deepcopy(doc["providers"]["gcp-a"]), project_id="proj-b")
        doc["pools"].append(dict(copy.deepcopy(doc["pools"][-1]), name="rent-b", host="fixed-host"))
        doc["pools"][0]["enable"] = True
        stub.pools["pool-rent-b"] = dict(stub.pools["pool-rent-a"], id="pool-rent-b", runner_prefix="rent-b", provider_name="gcp-b")
        stub.providers = {name: pv["kind"] for name, pv in doc["providers"].items()}
        with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
            self.garm_tick(doc)
        self.assertEqual(self.on(stub), {"fixed": True, "rent-a": False, "rent-b": False})

    def test_a_fixed_pool_applied_after_the_open_ticks_file_check_stays_on(self):
        original = self.path.read_text()
        for says in (True, False):   # GARM's word, and the file's alone
            self.path.write_text(original)
            (self.t / "meter.json").unlink(missing_ok=True)
            stub, real, reads = self.stub_pools(), self.c.garm_read, []
            if says:
                self.garm_says(stub).providers["incus-b"] = "incus"
            def read(api, doc):   # the second is garm_plan's, after toggle() compared the file
                reads.append(1)
                if len(reads) == 2:
                    self.add_fixed_b(stub)
                return real(api, doc)
            with patch.object(self.c, "garm_read", side_effect=read):
                self.whole_tick(stub, self.now)
            self.assertEqual(self.on(stub), {"fixed": True, "fixed-b": True, "rent-a": True}, says)

    def test_garms_provider_list_notes_only_what_render_wrote(self):
        stub = self.stub_pools()
        def kinds(providers):
            stub.providers = providers
            with self.timer(stub):
                _, pools, _ = self.c.garm_read(self.c.garm_api(self.doc), self.doc)
            return {p["runner_prefix"]: p.get("provider_kind") for p in pools if p["runner_prefix"] != "slow"}
        self.assertEqual(kinds({"incus-fixed": "incus", "gcp-a": "gcp"}), {"fixed": "incus", "rent-a": "gcp"})
        self.assertEqual(kinds({"incus-fixed": None, "gcp-a": "azure"}), {"fixed": None, "rent-a": None})
        self.assertEqual(kinds(None), {"fixed": None, "rent-a": None})   # unread: the file's word, as before
        self.assertIn('description = "incus provider, from the pools file"', "".join(self.c.garm.render(self.doc).values()))

    def test_a_half_down_pool_beside_a_queue_that_comes_and_goes_pages_once(self):
        labels = list(self.doc["share_labels"])
        queue = [{"id": 1, "labels": labels, "created_at": "2026-12-15T11:59:58Z"}]
        ask, state, pools = Mock(), {}, list(self.stub_pools().pools.values())
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_open.return_value = (7, None)
        ask.issue_state.return_value = (True, None)
        tags = [{"name": x} for x in ["runner-pool-id=pool-fixed", *self.c.garm.tags_of(self.doc["pools"][0])]]
        up = [{"name": "f%d" % i, "status": "online", "busy": True, "labels": tags}
              for i in range(self.doc["pools"][0]["max"])]
        def tick(queued, runners=()):
            out = self.d.notices(self.c, self.doc, pools, {}, list(runners), queue if queued else [], [labels], set(), state,
                                 {"complete_at": self.now}, self.now, {})
            self.d.deliver(self.c, [n for n in out if n["key"].startswith("fixed-half:")], state, False, self.t / "desk.json")
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            for i in range(2 * self.d.QUEUE_CLEAR):
                tick(i % 2 == 0)
            self.assertEqual((ask.issue_open.call_count, ask.issue_state.call_count), (1, 0))
            for _ in range(2 * self.d.QUEUE_CLEAR):   # a lull is no recovery while the pool is down
                tick(False)
            tick(True)
            self.assertEqual((ask.issue_open.call_count, ask.issue_state.call_count), (1, 0))
            for _ in range(self.d.QUEUE_CLEAR):
                tick(False, up)
        self.assertEqual((ask.issue_open.call_count, ask.issue_state.call_count), (1, 1))

    # Its second round's.
    def test_an_unserved_set_whose_queue_empties_for_a_tick_pages_once(self):
        ask, state = Mock(), {}
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_open.return_value = (7, None)
        ask.issue_state.return_value = (True, None)
        key = {"key": "unserved:a", "body": "b", "label": "stall", "loud": True}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            for i in range(9):
                self.d.deliver(self.c, [] if i % 2 else [key], state, False, self.t / "desk.json")
        self.assertEqual((ask.issue_open.call_count, ask.issue_state.call_count), (1, 0))

    def test_the_read_budget_ending_in_any_garm_call_closes_rent(self):
        for slow in ("/providers", "/controller"):
            self.path.write_text(json.dumps(self.doc))
            (self.t / "meter.json").unlink(missing_ok=True)
            stub, handlers = self.garm_says(self.stub_pools()), []
            real = stub.urlopen
            def urlopen(req, timeout=None):
                if req.full_url.endswith(slow) and len(handlers) == 1:
                    handlers.append(None)
                    handlers[0](self.m.signal.SIGALRM, None)   # the alarm, inside this call
                return real(req, timeout)
            stub.urlopen = urlopen
            def handler(signum, fn):
                handlers.append(fn) if not handlers else None
            with self.timer(stub), patch.object(self.m.signal, "signal", side_effect=handler), patch.object(self.m.signal, "alarm"), \
                    patch.object(self.m, "peer", return_value=self.b), patch.object(self.m, "inventory", return_value=({}, [])), \
                    patch.object(self.c, "runners_of", return_value=([], None)):
                self.assertEqual(self.m.run(self.c, ".", self.doc, self.path, "meter", False), 3, slow)
            self.assertEqual(self.on(stub), {"fixed": True, "rent-a": False})
            self.assertIn("budget expired", self.m.read(self.t / "meter.json")["error"])

    def take_over(self, stub):
        """An operator turns the rented pool on, in the file and by apply."""
        doc = self.m.read(self.path)
        doc["pools"][-1].update(enabled=True)
        doc["pools"][-1].pop("meter_disabled", None)
        self.path.write_text(json.dumps(doc))
        stub.pools["pool-rent-a"]["enabled"] = True

    def test_rent_applied_after_the_open_ticks_file_read_stays_on(self):
        self.doc["pools"][-1]["enabled"] = False
        self.path.write_text(json.dumps(self.doc))
        stub, real, reads = self.stub_pools(), self.c.garm_read, []
        stub.pools["pool-rent-a"]["enabled"] = False
        def read(api, doc):   # the second is garm_plan's
            reads.append(1)
            if len(reads) == 2:
                self.take_over(stub)
            return real(api, doc)
        with patch.object(self.c, "garm_read", side_effect=read):
            self.assertIn("changed since it was read", self.whole_tick(stub, self.now))
        self.assertEqual(self.whole_tick(stub, self.now + 60), 0)
        self.assertTrue(stub.pools["pool-rent-a"]["enabled"])

    def test_a_pool_taken_over_by_hand_leaves_the_meters_claim_through_a_failed_tick(self):
        original = self.path.read_text()
        for form in ("during an open tick", "before a closure GARM refuses"):
            self.path.write_text(original)
            (self.t / "meter.json").unlink(missing_ok=True)
            stub = self.stub_pools()
            self.assertEqual(self.whole_tick(stub, self.now, cloud="cloud unread"), 3)
            self.assertEqual(self.m.read(self.t / "meter.json")["meter_closed"], ["rent-a"])
            if form == "during an open tick":
                self.whole_tick(stub, self.now + 60, runners=lambda *a, **k: (self.take_over(stub), ([], None))[1])
            else:
                self.take_over(stub)
                stub.refuse = lambda b, create: "no"
                self.assertEqual(self.whole_tick(stub, self.now + 60, cloud="cloud unread"), 3)
                stub.refuse = lambda b, create: None
            self.assertEqual(self.m.read(self.t / "meter.json")["meter_closed"], [], form)
            stub.pools["pool-rent-a"]["enabled"] = False   # the operator's, in GARM alone
            self.assertEqual(self.whole_tick(stub, self.now + 120), 0)
            self.assertFalse(stub.pools["pool-rent-a"]["enabled"], form)

    def test_a_seen_idle_carriers_reset_outlives_a_refused_delivery(self):
        ask, desk = Mock(), self.t / "desk.json"
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_open.return_value = (None, "HTTP 502")
        ask.issue_state.return_value = (True, None)
        self.m.save(desk, {"clear": {"idle:a": self.d.QUEUE_CLEAR - 1}, "sent": {"idle:a": 8}, "idle": ["a"]})
        alarm = {"key": "meter-silent", "body": "b", "label": "outage", "loud": True}
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            with self.assertRaisesRegex(self.c.Unreadable, "HTTP 502"):   # seen for one tick, so not pending
                self.d.deliver(self.c, [alarm], self.m.read(desk), False, desk)
            for quiet in range(self.d.QUEUE_CLEAR):   # as tick() does: the state saved after each delivery
                ask.issue_state.assert_not_called()
                state = dict(self.m.read(desk), idle=[], outbox={})
                self.d.deliver(self.c, [], state, False, desk)
                self.m.save(desk, state)
            ask.issue_state.assert_called_once()

    def test_a_drift_bug_holds_every_line_of_its_pool(self):
        stub, state = self.stub_pools(), {}
        stub.pools["pool-fixed"]["max_runners"] -= 1
        stub.pools["pool-fixed"]["tags"] = list(stub.pools["pool-fixed"]["tags"]) + [{"name": "old-label"}]
        def bodies():
            out = self.d.notices(self.c, self.doc, list(stub.pools.values()), stub.controller, [], [], [], set(), state,
                                 {"complete_at": self.now}, self.now, stub.repo)
            return [n["body"] for n in out if n["key"].startswith("pool-drift:update   fixed ")]
        self.assertEqual(bodies(), [])
        body, = bodies()
        self.assertIn("max_runners", body)
        self.assertIn("old-label", body)


    # The fifth fix round's.
    def test_a_closure_reads_no_pool_by_id_and_no_controller(self):
        stub, call, asked = self.stub_pools(), self.c.garm.Api.call, []
        def noted(api, method, at, *args, **kwargs):
            asked.append((method, at))
            return call(api, method, at, *args, **kwargs)
        with self.timer(stub), patch.object(self.c.garm.Api, "call", noted):
            self.m.toggle(self.c, ".", self.path, self.doc, True, False)   # GARM unread by the tick: LIVE is None
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        first = next(i for i, (method, _) in enumerate(asked) if method == "PUT")
        self.assertEqual(asked[:first], 2 * [("GET", "/repositories"), ("GET", "/repositories/repo-1/pools"), ("GET", "/providers")])
        self.assertEqual([at for method, at in asked if method == "GET" and at.startswith(("/pools/", "/controller"))], [])

    def test_a_misspelled_money_key_closes_rent(self):
        stub, bad = self.stub_pools(), copy.deepcopy(self.doc)
        bad["money"]["armd"] = bad["money"].pop("armed")
        self.assertRegex("\n".join(self.c.garm.validate(bad)), r"^money\.armd: not a field")
        self.m.save(self.m.last_good(self.path), self.doc)
        with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
            self.garm_tick(bad)
        self.assertFalse(stub.pools["pool-rent-a"]["enabled"])
        self.assertTrue(self.m.last_good(self.path).exists())
        noted = dict(self.doc, money=dict(self.doc["money"], _why="a note", desk_armed=True, floor_ssh="floor"))
        self.assertEqual(self.c.garm.validate(noted), [])

    def retired(self):
        """The pools file with its one rented pool, host and provider rows taken out."""
        doc = copy.deepcopy(self.doc)
        doc["pools"] = [p for p in doc["pools"] if p["name"] != "rent-a"]
        del doc["hosts"]["rent-a"], doc["providers"]["gcp-a"]
        self.assertEqual(self.c.garm.validate(doc), [])
        return doc

    def test_a_retired_providers_vm_is_billed_until_it_is_gone(self):
        # GARM's own is charged until deleted, powered off or not; a legacy one, by its status, holds nothing once stopped.
        for name, off, hours in (("rent-a-x", "RUNNING", 25), ("rent-a-x", "TERMINATED", 25), ("old-burst", "TERMINATED", 1.5)):
            with self.subTest(name=name, off=off):
                self.retire_beside(name, off, hours)

    def retire_beside(self, name, off, hours):
        vm = {"id": "5", "name": name, "creationTimestamp": "2026-12-15T11:00:00Z", "status": "RUNNING",
              "machineType": "types/n4a-standard-2"}
        gone = dict(vm, status=off, **({"lastStopTimestamp": "2026-12-15T12:30:00Z"} if off == "TERMINATED" else {}))
        state, asked = {}, []
        def tick(doc, vms, hours):
            nonlocal state
            asked.clear()
            def cloud(project, kind):
                asked.append(project)
                return vms if (project, kind) == ("proj-a", "instances") else []
            now = self.now + 3600 * hours
            with patch.object(self.m, "cloud", cloud), patch.object(self.m.subprocess, "run", return_value=Mock(returncode=0, stdout="[]")):
                rows, _ = self.m.inventory(doc, now, state.get("resources"), state.get("at"))
            state = self.m.account(self.b, state, rows, now, "2026-12-01")
            return self.b.month_spend(state["ledger"], now)
        tick(self.doc, [vm], 0)
        tick(self.retired(), [gone], 1)
        self.assertAlmostEqual(tick(self.retired(), [gone], 24), .08 * hours, places=5)
        self.assertEqual("proj-a" in asked, hours == 25)
        tick(self.retired(), [], 25)   # its last read finds it gone
        tick(self.retired(), [], 26)
        self.assertEqual(set(asked), {"images"})

    def test_the_desk_still_looks_for_a_retired_providers_vm(self):
        vm = {"name": "rent-a-x", "creationTimestamp": "2026-12-15T11:59:00Z"}
        self.m.save(self.t / "meter.json", {"complete_at": self.now, "resources": {
            "proj-a/vm/5": {"status": "RUNNING"}, "images/vm/6": {"status": "RUNNING"}, "gone/vm/7": {"status": "TERMINATED"}}})
        self.doc = self.retired()
        for armed, seen in ((True, ["proj-a"]), (False, [])):
            self.doc["money"]["armed"], asked = armed, []
            keys, _, _ = self.desk_tick(cloud=lambda project, kind: asked.append(project) or [vm])
            self.assertEqual((asked, "vm:rent-a-x" in keys), (seen, armed))

    def test_a_pool_whose_runners_lack_an_asked_label_pages_once(self):
        labels = [*self.doc["share_labels"], "linux-heavy"]
        self.assertIn("linux-heavy", self.c.garm.tags_of(self.doc["pools"][0]))
        job = {"id": 1, "labels": labels, "created_at": "2026-12-15T11:59:58Z"}
        ask, state, pools = Mock(), {}, list(self.stub_pools().pools.values())
        ask.logbook.return_value = ("example/logbook", None)
        ask.issue_open.return_value = (7, None)
        ask.issue_state.return_value = (True, None)
        old = [{"name": x} for x in ["runner-pool-id=pool-fixed", *self.doc["share_labels"]]]   # registered before the tag
        up = [{"name": "f%d" % i, "status": "online", "busy": True, "labels": old} for i in range(self.doc["pools"][0]["max"])]
        with patch.object(self.c.common, "tool", return_value="/stub/ask"), patch.object(self.m, "peer", return_value=ask):
            for i in range(60):   # a heavy job queued 3 minutes in 20
                out = self.d.notices(self.c, self.doc, pools, {}, up, [job] if i % 20 < 3 else [], [labels], set(), state,
                                     {"complete_at": self.now}, self.now, {})
                self.d.deliver(self.c, [n for n in out if n["key"].startswith("fixed-half:")], state, False, self.t / "desk.json")
        self.assertEqual((ask.issue_open.call_count, ask.issue_state.call_count), (1, 0))

    def test_a_job_queued_on_the_old_lane_still_waits_once_the_lane_moves(self):
        job = {"id": 1, "labels": [*self.doc["share_labels"], "linux-heavy"], "created_at": "2026-12-15T11:00:00Z"}
        other = dict(job, id=2, labels=["ubuntu-latest"])
        pools = list(self.stub_pools().pools.values())
        keys = {n["key"] for n in self.d.notices(self.c, self.doc, pools, {}, [], [job, other], [], set(), {},
                                                 {"complete_at": self.now}, self.now, {})}
        self.assertEqual({k for k in keys if k.startswith("queue:")}, {self.qkey(job["labels"])})

    def test_an_unread_cloud_beside_a_disarmed_meter_alarms(self):
        def unread(project, kind):
            raise ValueError("cloud proj-a/instances unread")
        for armed in (True, False):
            (self.t / "desk.json").unlink(missing_ok=True)
            self.doc["money"]["armed"] = armed
            keys, state, held = self.desk_tick(cloud=unread)
            self.assertNotIn("cloud-silent", keys)
            self.m.save(self.t / "desk.json", state)
            keys, state, held = self.desk_tick(cloud=unread, at=300)
            self.assertEqual("cloud-silent" in keys, not armed)   # an armed meter's own silence alarms
            self.assertIn("cloud-silent", held)
            self.m.save(self.t / "desk.json", state)
            keys, state, held = self.desk_tick(at=360)
            self.assertNotIn("cloud_low", state)
            self.assertNotIn("cloud-silent", {*keys, *held})


    # Its second round's.
    def test_armed_of_the_wrong_type_closes_rent(self):
        for key, value in (("armed", "true"), ("armed", 1), ("desk_armed", "yes")):
            stub, bad = self.stub_pools(), copy.deepcopy(self.doc)
            bad["money"][key] = value
            self.assertEqual(self.c.garm.validate(bad), ["money.%s: true or false" % key])
            self.m.save(self.m.last_good(self.path), self.doc)
            with self.timer(stub), self.assertRaisesRegex(self.c.Unreadable, "rent closed from the last good"):
                self.garm_tick(bad)
            self.assertFalse(stub.pools["pool-rent-a"]["enabled"])

    def test_an_orphans_alarm_outlives_a_disarm_and_a_torn_receipt(self):
        vm = {"name": "rent-a-x", "creationTimestamp": "2026-12-15T11:59:00Z"}
        receipt, desk = self.t / "meter.json", self.t / "desk.json"
        held = {"complete_at": self.now, "resources": {"proj-a/vm/5": {"status": "RUNNING"}}}
        self.doc = self.retired()
        def tick(armed, torn, vms=(vm,)):
            self.doc["money"]["armed"] = armed
            receipt.write_text("{" if torn else json.dumps(held))
            keys, state, _ = self.desk_tick(cloud=lambda project, kind: list(vms) if project == "proj-a" else [])
            self.m.save(desk, dict(state, sent={k: 7 for k in keys if k.startswith("vm:")}))   # as deliver() leaves it
            return "vm:rent-a-x" in keys
        self.assertEqual([tick(*at) for at in ((True, False), (False, False), (False, False), (True, True), (True, False))], [True] * 5)
        held["resources"] = {}
        self.assertFalse(tick(True, False, []))
        self.assertFalse(tick(True, False))   # closed: its project is read no more
        self.assertEqual(self.m.read(desk)["vm_projects"], {})

    def test_apply_judges_a_pool_the_meter_closed_as_coming_back(self):
        rent = next(p for p in self.doc["pools"] if p["name"] == "rent-a")
        rent.update(enabled=False, meter_disabled=True)
        with patch.object(self.c, "garm_routed", return_value=([[*rent["tags"]]], set())), patch.object(self.c, "garm_pins", return_value=None):
            self.assertEqual(self.c.garm_refusals(".", self.doc, "acct-o/repo-x"), [])
            rent["max"] = 20
            self.assertRegex("\n".join(self.c.garm_refusals(".", self.doc, "acct-o/repo-x")), "past its quota row")
            rent["meter_disabled"] = False   # an operator's stop: nothing reopens it
            self.assertNotRegex("\n".join(self.c.garm_refusals(".", self.doc, "acct-o/repo-x")), "past its quota row")


if __name__ == "__main__":
    unittest.main()
