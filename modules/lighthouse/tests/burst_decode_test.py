#!/usr/bin/env python3
"""S13's supplied snapshots: no filesystem, network, adoption or moves.
    python3 modules/lighthouse/tests/burst_decode_test.py"""
import copy
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import burst as rule  # noqa: E402
import burst_decode as decoder  # noqa: E402
import burst_notices as notices  # noqa: E402
import burst_limits as limits  # noqa: E402
import burst_live as live  # noqa: E402
import burst_window as window  # noqa: E402
import burst_limits_test as examples  # noqa: E402
from budget_notice import make_event  # noqa: E402

A1, T0 = examples.A1, examples.T0


class Decode(unittest.TestCase):
    def setUp(self):
        self.f = examples.Limits()
        self.f.setUp()
        self.f.tick()
        self.config = copy.deepcopy(self.f.burst)
        self.arm = {"armed": True, "at": T0, "guard": dict(self.f.guard, cutover=False)}
        self.state = {"where": {v["name"]: rule.where(v) for v in self.config["vms"]}, "guard_stops": {},
                      "requests": {A1: T0}, "guard": {"track": self.f.track, "saved": self.f.saved,
                      "last_cfg": self.f.policy()["cfg"], "observations": {}, "pending_vms": {}}}
        self.rows = []

    def inputs(self):
        return {k: json.dumps(v) for k, v in (("config", self.config), ("arm", self.arm), ("state", self.state),
                                             ("budgets", {"gcp": self.f.gcp}))}

    def decode(self, **kw):
        contents = self.inputs()
        contents.update(kw.pop("contents", {}))
        before = copy.deepcopy(contents)
        with mock.patch("builtins.open", side_effect=AssertionError("decoder opened a file")):
            got = decoder.decode(contents, T0, valid_state=live.valid_state, rows=kw.pop("rows", self.rows), **kw)
        self.assertEqual(contents, before)
        return got

    def codes(self, got):
        return {c for c, _ in got["faults"]}

    def legacy(self):
        self.arm = {"armed": True, "at": T0}
        self.state = {"requests": {"fast-1": T0}}

    def test_a_whole_record_projects_once_without_changing_evidence(self):
        got = self.decode()
        self.assertEqual((got["mode"], got["writable"], got["faults"]), ("guarded", True, []))
        self.assertEqual(got["view"]["requests"], {"fast-1": T0})
        self.assertEqual((got["track"], got["saved"]), (self.f.track, self.f.saved))
        self.assertFalse(decoder.ADOPTION_ALLOWED)
        self.assertIn("spend_guard", rule.config(self.config)[1])

    def test_legacy_false_and_sole_unparseable_state_keep_mains_road(self):
        self.legacy()
        self.config["spend_guard"] = False
        for text, stateless in ((None, False), ("null", True), ("{", True), ('{"requests": []}', True),
                                ('{"requests": [], "requests": {"fast-1": 4}}', False)):
            got = self.decode(contents={"state": text})
            self.assertEqual((got["mode"], got["stateless"], got["marks"]), ("legacy", stateless, []))
        self.assertEqual(self.decode(errors={"state": "failed open"})["mode"], "legacy")
        got = self.decode(contents={"config": None})
        self.assertEqual((got["mode"], got["cfg"], got["cfg_error"]), ("legacy", None, None))
        for key in ("arm", "config"):
            self.assertEqual(self.decode(errors={key: "failed decode"})["mode"], "fault")

    def test_each_durable_marker_preserves_bad_state_and_never_falls_back(self):
        del self.config["spend_guard"]
        for state in ({"guard_stops": {}}, {"where": {}}, {"guard": None}, {"guard_stops": [], "rule": []}):
            self.arm = {"armed": False}
            got = self.decode(contents={"state": json.dumps(state)})
            self.assertEqual((got["mode"], got["state"], got["writable"]), ("fault", state, False))
            self.assertIn("map-unread", {c for c, _ in got["policy"]["why"]})
        self.arm = {"armed": True, "at": T0, "guard": self.f.guard}
        for text in (None, "null", "{", '{"guard": null}', '{"requests": []}'):
            got = self.decode(contents={"state": text})
            self.assertEqual((got["mode"], got["writable"]), ("fault", False))

    def test_duplicates_partial_records_and_bad_nested_values_refuse_reuse(self):
        inputs = self.inputs()
        for key in ("config", "arm", "state"):
            repeated = {"config": '"spend_guard": false,', "arm": '"armed": false,', "state": '"guard": null,'}[key]
            got = self.decode(contents={key: "{" + repeated + inputs[key][1:]})
            self.assertEqual(got["mode"], "guarded" if key == "config" else "fault")
            self.assertIn(key + "-unread", self.codes(got))
            if key != "state":
                self.assertEqual((got["policy"]["vms"], got["policy"]["drain"]), ({}, {}))   # a refused record names no target
        for bad in (None, [], {}, {"armed": 1}, {"armed": True}, {"armed": False, "guard": {"cutover": "yes"}}):
            self.assertEqual(self.decode(contents={"arm": json.dumps(bad)})["mode"], "fault")
        for field, bad in (("track", None), ("saved", None), ("last_cfg", {"vms": [], "bars": {}}),
                           ("observations", {A1: {"at": T0}}), ("pending_vms", {A1: {"name": "fast-1"}}),
                           ("evaluation", []), ("evaluation", {"as_of": "now"}), ("notices", {})):
            state = copy.deepcopy(self.state)
            state["guard"][field] = bad
            got = self.decode(contents={"state": json.dumps(state)})
            self.assertEqual((got["mode"], got["writable"]), ("fault", False), field)
            self.assertIsNotNone(got["track"])
        for bad in (dict(self.state, where={"a": A1, "b": A1}), dict(self.state, requests={"fast-1": T0}),
                    dict(self.state, guard_stops={"fast-1": T0}), dict(self.state, requests={A1: "now"})):
            self.assertEqual(self.decode(contents={"state": json.dumps(bad)})["mode"], "fault")

    def test_missing_and_damaged_accounts_drain_and_track_never_initializes(self):
        del self.state["guard"]["track"]
        self.state["guard"]["saved"]["A"] = {"basis": "lost"}
        got = self.decode()
        self.assertEqual(got["track"], {})
        self.assertTrue({"track-unread", "saved-unread"} <= self.codes(got))
        self.assertIn("track-unread", {c for c, _ in window.window(got["track"], [], [], {}, {}, T0)["why"]})
        judged = limits.evaluate(got["policy"], self.f.track, [], [], self.f.seen, (), {}, got["saved"], T0)
        self.assertIn("saved-unread", judged["accounts"]["A"]["reasons"])
        self.assertEqual((judged["accounts"]["A"]["state"], judged["accounts"]["B"]["state"]), ("drain", "run"))

    def test_budgets_absence_null_bytes_and_failed_reads_keep_their_meanings(self):
        for text, err, named in ((None, None, True), ("null", None, False), ("{", None, False),
                                 (b"\xff", None, False), (None, "dangling link", False), (None, "failed open", False),
                                 ('{"gcp": {}, "gcp": {}}', None, False)):
            got = self.decode(contents={"budgets": text}, errors={"budgets": err})
            self.assertEqual(bool(got["policy"]["drain"]), named)
            self.assertEqual(got["budgets"] is None, text is None and err is None)
            self.assertEqual(got["files"]["budgets"]["present"], text is not None or err is not None)

    def test_only_healthy_first_use_or_attended_initialization_gets_none(self):
        self.legacy()
        self.rows = [{"at": T0 - 60, "usd": 1}]
        self.assertIsNotNone(self.decode()["track"])   # a live unadopted pass initializes nothing
        got = self.decode(preview=True)
        self.assertEqual((got["mode"], got["first_use"], got["track"], got["saved"], got["writable"]),
                         ("unadopted", True, None, None, False))
        self.assertTrue(self.decode(preview=True, contents={"arm": None})["first_use"])
        track = window.fold(got["track"], got["cfg"]["vms"], {}, self.rows, T0, {})
        judged = limits.evaluate(got["policy"], track, self.rows, [], self.f.seen, (), {}, got["saved"], T0)
        self.assertEqual(judged["month"]["month_spent_usd"], 1 + rule.disk_month(got["cfg"]))
        self.assertEqual({a["state"] for a in judged["accounts"].values()}, {"run"})
        self.arm["guard"] = dict(self.f.guard)
        self.assertEqual(self.decode()["mode"], "fault")   # interrupted adoption
        self.assertIsNone(self.decode(initializing=True)["track"])
        self.legacy()
        for rows in (None, [{"at": T0, "usd": 1, "where": A1}]):
            got = self.decode(rows=rows)
            self.assertEqual((got["mode"], got["first_use"], got["track"], got["recovery"]), ("unadopted", False, {}, True))
        got = self.decode(contents={"budgets": "null"}, preview=True)   # a policy that does not read is no lost evidence
        self.assertEqual((got["first_use"], got["recovery"], got["faults"], got["policy"]["freeze"]), (True, False, [], True))
        self.state = {"guard_stops": {}}
        self.assertEqual(self.decode(initializing=True)["mode"], "fault")

    def test_initialized_observations_pending_and_notice_trips_survive(self):
        g = self.state["guard"]
        g["observations"] = {A1: {"at": T0 - 91, "failed": True, "status": "RUNNING", "machine_type": "c4a-standard-8", "spot": True}}
        g["pending_vms"] = {A1: dict(g["last_cfg"]["vms"][0], started_at=T0 - 60, boot_s=300)}
        g["notices"] = notices.empty()
        g["notices"]["accounts"]["A"]["trip"] = {"net_usd": 1, "at": T0, "published_at": T0, "interval_start": T0}
        self.assertEqual(self.decode()["state"]["guard"], g)
        g["pending_vms"][A1]["instance"] = "other"
        self.assertEqual(self.decode()["mode"], "fault")

    def test_a_positive_reading_without_its_trip_blocks_a_newer_zero(self):
        known = notices.pairs(self.f.policy(), self.arm)

        def item(cost, mid, when):
            msg = make_event(cost=cost, message_id=mid, account=known["A"][0], budget_id=known["A"][1],
                             publish_time=when, interval_start="2027-01-01T08:00:00Z")["data"]["message"]
            return {"ackId": mid, "message": msg}

        def evaluate(record, saved):
            a = record["accounts"]["A"]
            net = {"A": {"at": a["reading"]["published_at"], "usd": a["reading"]["net_usd"], "tripped": a["trip"] is not None}}
            return limits.evaluate(self.f.policy(), self.f.track, [], [], self.f.seen, (), {}, saved, T0, net=net)

        positive = item(1, "positive", "2027-01-11T23:59:00Z")
        record = notices.fold([positive], known, notices.empty(), T0)["state"]
        stopped = evaluate(record, self.f.saved)
        self.assertEqual(stopped["accounts"]["A"]["state"], "stop")
        self.state["guard"].update(notices=record, saved=stopped["saved"])
        intact = self.decode()
        self.assertEqual((intact["mode"], intact["writable"]), ("guarded", True))
        zero = item(0, "zero", "2027-01-12T00:00:00Z")
        later = notices.fold([zero], known, intact["state"]["guard"]["notices"], T0)["state"]
        self.assertEqual(later["accounts"]["A"]["reading"]["net_usd"], 0)
        self.assertEqual(evaluate(later, stopped["saved"])["accounts"]["A"]["state"], "stop")
        self.state["guard"]["notices"]["accounts"]["A"]["trip"] = None
        evidence = self.inputs()["state"]
        got = self.decode()
        self.assertEqual((got["mode"], got["writable"], got["view"]), ("fault", False, None))
        self.assertIn("state-unread", self.codes(got))
        self.assertEqual((got["files"]["state"]["text"], got["state"]), (evidence, self.state))
        # Refused evidence cannot be replaced with the newer zero; the positive reading remains on record.
        self.assertEqual(got["state"]["guard"]["notices"]["accounts"]["A"]["reading"]["net_usd"], 1)

    def test_named_pending_activity_requires_recovery_in_preview_and_initialization(self):
        row = {"vm": "fast-1", "where": A1, "at": T0, "from": T0 - 60, "seconds": 60, "usd": 0.25}
        for committed, pending in (([row], []), ([], [row]), ([row], [row])):
            self.legacy()
            self.state["uncommitted"] = pending
            evidence = self.inputs()["state"]
            for preview in (False, True):
                got = self.decode(rows=committed, preview=preview)
                self.assertEqual((got["mode"], got["first_use"], got["initializing"], got["recovery"]),
                                 ("unadopted", False, False, True))
                self.assertEqual((got["track"], got["saved"], got["writable"]), ({}, {}, False))
                self.assertEqual(got["files"]["state"]["text"], evidence)
            self.arm["guard"] = dict(self.f.guard)
            got = self.decode(rows=committed, initializing=True)
            self.assertEqual((got["mode"], got["initializing"], got["recovery"], got["writable"]),
                             ("fault", False, True, False))
            self.assertEqual((got["track"], got["saved"], got["state"]["uncommitted"]), ({}, {}, pending))
        self.legacy()
        self.state["uncommitted"] = [{k: v for k, v in row.items() if k != "where"}]
        self.assertTrue(self.decode(preview=True)["first_use"])   # ordinary legacy pending rows are not adoption
        self.arm["guard"] = dict(self.f.guard)
        self.assertTrue(self.decode(initializing=True)["initializing"])

    def test_an_accounts_policy_fault_is_no_lost_evidence_on_a_host_never_adopted(self):
        self.legacy()
        self.f.gcp["accounts"]["A"]["observed_at"] = T0 - 8 * 86400
        self.rows = [{"at": T0 - 60, "usd": 1}]
        got = self.decode(preview=True)
        self.assertEqual((got["first_use"], got["recovery"], got["faults"], got["track"], got["saved"]), (True, False, [], None, None))
        track = window.fold(got["track"], got["cfg"]["vms"], {}, self.rows, T0, {})
        judged = limits.evaluate(got["policy"], track, self.rows, [], self.f.seen, (), {}, got["saved"], T0)
        self.assertEqual((judged["accounts"]["A"]["state"], judged["accounts"]["B"]["state"]), ("drain", "run"))
        self.assertIsNotNone(judged["month"]["month_spent_usd"])
        self.arm["guard"] = dict(self.f.guard)   # an initialization still wants a whole policy
        self.assertEqual((self.decode(initializing=True)["initializing"], self.decode(initializing=True)["mode"]), (False, "fault"))

    def test_an_unread_config_keeps_an_adopted_host_guarded_and_names_no_target(self):
        torn = self.inputs()["config"]
        for text, err in (("{", None), (None, None), (None, "failed open"), ("null", None),
                          ('{"spend_guard": true,' + torn[1:], None), (torn.replace('"spend_guard": true', '"spend_guard": "yes"'), None)):
            got = self.decode(contents={"config": text}, errors={"config": err})
            self.assertEqual((got["mode"], got["writable"], got["cfg"], got["recovery"]), ("guarded", True, None, False), (text, err))
            self.assertEqual([c for c, _ in got["faults"]], ["config-unread"])
            self.assertEqual((got["policy"]["vms"], got["policy"]["drain"], got["policy"]["freeze"], got["policy"]["cutover"]), ({}, {}, True, False))
            self.assertEqual(got["view"]["requests"], {"fast-1": T0})   # placed by the last good config
            track = window.fold(got["track"], None, {}, [], T0, {})
            judged = limits.evaluate(got["policy"], track, [], [], self.f.seen, (), {}, got["saved"], T0)
            self.assertTrue(all(limits.readable(judged["saved"][a]) for a in ("A", "B")))
            self.assertNotIn("repo", dict(got["policy"]["why"])["burst-config"])
            self.assertEqual(dict(got["policy"]["why"])["burst-config"], got["cfg_error"])
        self.assertIn("absent", self.decode(contents={"config": None})["cfg_error"])
        self.assertEqual(self.decode(contents={"config": None}, errors={"config": "denied"})["cfg_error"], "denied")
        self.config["month_ceiling_usd"] = -1
        got = self.decode()
        self.assertEqual([c for c, _ in got["policy"]["why"]], ["burst-config"])   # the key is set: never key-missing
        self.assertIn("month_ceiling_usd", got["cfg_error"])
        # Nothing less than a whole guarded record keeps it so.
        self.assertEqual(self.decode(contents={"config": "{", "state": "{"})["mode"], "fault")
        self.assertEqual(self.decode(contents={"config": "{", "arm": None})["mode"], "fault")
        self.assertEqual(self.decode(contents={"config": "{", "arm": "{"})["mode"], "fault")

    def test_a_last_config_of_another_release_is_no_lost_state(self):
        text = self.inputs()["config"]
        self.state["guard"]["last_cfg"]["bars"]["a_bar_since_dropped"] = 1
        got = self.decode()
        self.assertEqual((got["mode"], got["writable"], got["recovery"], self.codes(got)), ("guarded", True, False, {"last-cfg-unread"}))
        self.assertEqual(got["view"]["requests"], {"fast-1": T0})
        self.assertEqual(self.decode(contents={"config": "{"})["mode"], "fault")   # nothing else places the VMs then
        vms = self.state["guard"]["last_cfg"]["vms"]
        for lost in ([], [dict(vms[0], zone=None)], [vms[0], vms[0]], [None], None):
            self.state["guard"]["last_cfg"]["vms"] = lost
            self.assertEqual(self.decode(contents={"config": text})["mode"], "fault", lost)

    def test_one_unread_input_claims_no_other_loss(self):
        self.legacy()
        for kw, code, mode in (({"rows": None}, "ledger-unread", "unadopted"), ({"contents": {"arm": "{"}}, "arm-unread", "fault"),
                               ({"errors": {"arm": "denied"}, "contents": {"arm": None}}, "arm-unread", "fault")):
            got = self.decode(**kw)
            self.assertEqual((self.codes(got), got["mode"], got["recovery"], got["track"]), ({code}, mode, True, {}))
        self.setUp()
        self.assertEqual(self.codes(self.decode(contents={"state": "{"})), {"state-unread"})
        self.assertEqual(self.decode(contents={"state": json.dumps(dict(self.state, where={}))})["mode"], "fault")

    def test_a_marker_free_fault_is_never_stateless(self):
        self.legacy()
        self.config["spend_guard"] = False
        self.assertFalse(self.decode(contents={"config": None, "state": "{"})["stateless"])   # no config names no VM to stop
        got = self.decode(errors={"config": "denied"})
        self.assertEqual((got["mode"], got["cfg_error"]), ("fault", "denied"))
        for key in ("arm", "config"):
            got = self.decode(contents={key: "{", "state": "{"})
            self.assertEqual((got["mode"], got["stateless"], got["policy"]["mode"], got["policy"]["freeze"]), ("fault", False, "fault", True))

    def test_a_marker_free_arm_reads_as_main_reads_it_but_a_slip_of_guard_does_not(self):
        self.legacy()
        self.config["spend_guard"] = False
        self.assertEqual(self.decode(contents={"arm": '{"armed": true}'})["mode"], "legacy")
        for text in ('{"armed": true, "gaurd": {}}', '{"armed": 1}', '{"armed": true, "armed": true}', '{"armed": true, "at": "now"}'):
            self.assertEqual(self.decode(contents={"arm": text})["mode"], "fault", text)
        self.config["spend_guard"] = True
        self.assertEqual(self.decode(contents={"arm": '{"armed": true}'})["mode"], "fault")

    def test_lost_evidence_asks_for_recovery(self):
        self.assertFalse(self.decode()["recovery"])
        for text in (None, '{"armed": false}'):
            got = self.decode(contents={"arm": text})
            self.assertEqual((got["mode"], got["recovery"], got["writable"]), ("guarded", True, False))
            self.assertIn("map-unread", {c for c, _ in got["policy"]["why"]})
        del self.state["guard"]["track"]
        got = self.decode()
        self.assertEqual((got["mode"], got["recovery"]), ("guarded", True))

    def test_a_key_lost_from_an_initialized_guard_is_unusable_state(self):
        for key in ("observations", "pending_vms", "last_cfg"):
            state = copy.deepcopy(self.state)
            del state["guard"][key]
            got = self.decode(contents={"state": json.dumps(state)})
            self.assertEqual((got["mode"], got["writable"], got["recovery"]), ("fault", False, True), key)
        self.assertNotIn("notices", self.state["guard"])   # optional until its intake exists
        self.assertEqual(self.decode()["mode"], "guarded")

    def test_each_problem_is_listed_once(self):
        for contents in ({"state": json.dumps(dict(self.state, requests={"fast-1": T0}))}, {"config": "{"}, {"state": "{"}):
            codes = [c for c, _ in self.decode(contents=contents)["faults"] if c in ("state-unread", "config-unread")]
            self.assertEqual(len(codes), 1, contents)

    def recursion_fault(self, got, contents, code):
        self.assertEqual((got["mode"], got["writable"], got["view"], got["binding"]), ("fault", False, None, None))
        self.assertFalse(got["first_use"] or got["initializing"])
        self.assertFalse(got["stateless"])
        self.assertIn(code, self.codes(got))
        self.assertIs(got["state"], got["files"]["state"]["obj"])
        for key, text in contents.items():
            self.assertEqual(got["files"][key]["text"], text)

    def test_post_parse_recursion_is_contained_at_projection_policy_and_late_validation(self):
        for module, function, code in ((decoder.burst_guard, "load", "state-unread"),
                                      (decoder.policy, "read", "inputs-unread"),
                                      (decoder.burst_limits, "readable", "inputs-unread")):
            with mock.patch.object(module, function, side_effect=RecursionError("injected after parsing")):
                got = self.decode()
            self.recursion_fault(got, self.inputs(), code)
        self.legacy()
        self.config["spend_guard"] = False
        with mock.patch.object(live, "valid_state", side_effect=RecursionError("injected legacy validation")):
            got = self.decode()
        self.recursion_fault(got, self.inputs(), "inputs-unread")

    def test_real_nested_state_preserves_evidence_and_ordinary_account_faults_stay_local(self):
        # Real nesting exercises the readers, but no chosen depth must exhaust every Python's recursion limit.
        for field in ("saved", "aux"):
            for depth in (50, 550, 600):
                state = copy.deepcopy(self.state)
                if field == "saved":
                    state["guard"]["saved"]["A"] = {"basis": "nested-value"}
                else:
                    state["aux"] = "nested-value"
                text = json.dumps(state).replace('"nested-value"', "[" * depth + "0" + "]" * depth)
                got = self.decode(contents={"state": text})
                if got["mode"] == "fault":
                    self.recursion_fault(got, dict(self.inputs(), state=text), "state-unread")
                else:
                    self.assertEqual((got["mode"], got["writable"]), ("guarded", True))
                    self.assertEqual(got["files"]["state"]["text"], text)
                    if field == "saved":
                        self.assertIn("saved-unread", self.codes(got))
        self.state["guard"]["saved"]["A"] = {"basis": []}
        got = self.decode()
        self.assertEqual((got["mode"], got["writable"]), ("guarded", True))
        judged = limits.evaluate(got["policy"], got["track"], [], [], self.f.seen, (), {}, got["saved"], T0)
        self.assertEqual((judged["accounts"]["A"]["state"], judged["accounts"]["B"]["state"]), ("drain", "run"))

    def test_real_duplicate_policy_expansion_preserves_all_original_inputs(self):
        text = '{"gcp":{"accounts":{' + ",".join(['"A":{}'] * 1100) + '}}}'
        got = self.decode(contents={"budgets": text})
        self.assertIsNone(got["files"]["budgets"]["error"])   # flat JSON parsed before policy expansion
        if got["mode"] == "fault":
            self.recursion_fault(got, dict(self.inputs(), budgets=text), "inputs-unread")
        else:
            self.assertTrue(got["policy"]["freeze"])
            self.assertEqual(got["files"]["budgets"]["text"], text)

    def test_torn_fields_never_crash_or_become_first_use(self):
        for source, key in (("config", "vms"), ("config", "spend_guard"), ("arm", "guard"), ("arm", "armed"),
                            ("state", "where"), ("state", "requests"), ("state", "rule"), ("state", "guard_stops"),
                            *(("guard", key) for key in decoder.GUARD_KEYS)):
            for bad in (None, False, 1, "lost", [], {}, {"lost": []}):
                raw = {k: json.loads(v) for k, v in self.inputs().items()}
                (raw["state"]["guard"] if source == "guard" else raw[source])[key] = bad
                got = self.decode(contents={k: json.dumps(v) for k, v in raw.items()})
                self.assertFalse(got["first_use"], (source, key, bad))
                self.assertIsNotNone(got["track"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
