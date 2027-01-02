"""S18 journal boundaries and the final reread, with real scratch state/ledger files and synthetic evidence.
Called by burst.sh with <bin/burst> <scratch dir>. No cloud, network, pulls or acknowledgements."""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

# A focused check may run this file alone; the full burst.sh road supplies its own isolated home and config.
if len(sys.argv) == 1:
    _scratch = tempfile.TemporaryDirectory(prefix="burst-tick-")
    unittest.addModuleCleanup(_scratch.cleanup)
    _root = Path(_scratch.name)
    for _key, _folder in (("HOME", "hm"), ("REGATTA_CONFIG", "config")):
        (_root / _folder).mkdir()
        os.environ[_key] = str(_root / _folder)
    sys.argv += [str(Path(__file__).resolve().parents[1] / "bin/burst"), str(_root)]

import burst_decide_test as base  # noqa: E402
import burst_tick as tick  # noqa: E402
import burst_notices as notices  # noqa: E402

b, live, rule = base.b, base.live, base.rule
A1, B1, B2, NOW = base.A1, base.B1, base.B2, base.NOW


class Tick(base.Decide):
    def setUp(self):
        super().setUp()
        self.sent, self.roads, self.refused = [], {}, False
        def alarm(b, state, key, body, budget=False, now=None, repeat=False):
            self.roads[key] = (budget, repeat)
            sent = state.setdefault("alarms", {})
            if not self.refused and (key not in sent or repeat and now - sent[key] >= 3600):
                self.sent.append((key, body, now))
                sent[key] = now
        p = patch.object(live, "alarm", alarm)
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(live, "time", base.SimpleNamespace(time=lambda: self.clock[0]))
        p.start()
        self.addCleanup(p.stop)

    def seed(self, **kw):
        snap = self.snap(**kw)
        for key, path in (("config", b.config_path(self.args)), ("arm", self.cfgd / "burst-arm.json"),
                          ("budgets", self.cfgd / "ci-budgets.json"), ("state", b.state_file(False))):
            path.write_text(snap["files"][key]["text"])
        b.ledger_file().write_text("".join(json.dumps(r) + "\n" for r in snap["rows"] or ()))
        return snap

    def saved(self):
        return json.loads(b.state_file(False).read_text())

    def run_tick(self, snap=None, move=None):
        snap = snap or live.snapshot(b, self.args, True)
        return tick.run(b, self.args, snap, ev=self.gather(snap), move=move, clock=lambda: self.clock[0])

    def test_journal_precedes_append_and_the_empty_adapter_sends_nothing(self):
        self.up(A1)
        snap = self.seed()
        ev = self.gather(snap, jobs=30)
        self.assertTrue(tick.decide.decide(snap, ev, NOW)["moves"])
        append, copies = live.append, []
        def checked(path, row):
            state = self.saved()
            self.assertIn(row, state["uncommitted"])
            self.assertTrue({"bill", "uncommitted", "guard", "guard_stops", "where"} <= set(state))
            self.assertEqual(set(state["guard"]), set(self.d.state["guard"]) | {"evaluation"})
            copies.append(state)
            append(path, row)
        with patch.object(live, "append", checked), patch.object(b, "gcloud") as power:
            self.assertEqual(tick.run(b, self.args, snap, ev=ev, clock=lambda: self.clock[0]), 0)
        power.assert_not_called()
        self.assertTrue(copies)
        state = self.saved()
        self.assertEqual(state["uncommitted"], [])
        self.assertTrue(state["guard"]["evaluation"]["armed"])
        self.assertEqual(state["guard"]["evaluation"]["vm_observed_at"], NOW)
        self.assertTrue(self.snap(state=state)["writable"])
        self.assertNotIn("example-pa", json.dumps(state["guard"]["evaluation"]))

    def test_each_failed_save_permanently_closes_the_move_adapter(self):
        keep = live.keep
        for boundary in (1, 2, 3, 4):
            self.seed()
            called, move = [0], Mock()
            def interrupted(path, obj):
                if path == b.state_file(False):
                    called[0] += 1
                    if called[0] == boundary:
                        return False
                return keep(path, obj)
            # Tail save is after the adapter; its failure closes a later adapter's Writer.keep(), tested below.
            with patch.object(live, "keep", interrupted):
                self.assertEqual(self.run_tick(move=move), 3)
            self.assertEqual(move.call_count, int(boundary == 4))
            self.assertTrue(self.snap(state=self.saved())["writable"])
        self.seed()
        def poisoned(decision, ev, writer):
            writer.state["requests"]["no-binding"] = NOW
            self.assertFalse(writer.keep())
            del writer.state["requests"]["no-binding"]
            self.assertFalse(writer.keep())   # no recovery to admissions within the tick
        self.assertEqual(self.run_tick(move=poisoned), 3)
        self.assertNotIn("no-binding", self.saved()["requests"])

    def test_atomic_failure_preserves_original_bytes_and_sends_no_move(self):
        self.up(A1)
        for boundary in ("fsync", "replace"):
            self.seed()
            before = b.state_file(False).read_bytes()
            move = Mock()
            with patch.object(live.os, boundary, side_effect=OSError("disk refused")):
                self.assertEqual(self.run_tick(move=move), 3)
            move.assert_not_called()
            self.assertEqual(b.state_file(False).read_bytes(), before)
            self.assertEqual(list(self.state_d.glob("burst.json.*")), [])

    def test_late_budget_loss_is_saved_and_returns_a_fault(self):
        self.seed()
        def lost(*_):
            (self.cfgd / "ci-budgets.json").write_text("{bad")
        self.assertEqual(self.run_tick(move=lost), 3)
        self.assertTrue(self.saved()["guard"]["evaluation"]["faults"])

    def test_partial_append_and_lost_clear_save_recover_without_double_billing(self):
        self.up(A1)
        self.up(B1)
        append, keep = live.append, live.keep
        for failure in ("partial", "clear"):
            self.seed()
            called = [0]
            def partial(path, row):
                called[0] += 1
                if called[0] == 2:
                    raise OSError("full")
                append(path, row)
            def no_clear(path, obj):
                if path == b.state_file(False) and obj.get("bill") and not obj["uncommitted"]:
                    return False
                return keep(path, obj)
            with patch.object(live, "append", partial if failure == "partial" else append), \
                    patch.object(live, "keep", no_clear if failure == "clear" else keep):
                self.assertEqual(self.run_tick(), 3)
            pending = self.saved()["uncommitted"]
            self.assertEqual(len(pending), 2)
            self.assertEqual(self.run_tick(), 0)
            rows = b.ledger_rows()[0]
            self.assertEqual(rows, pending)
            self.assertEqual(self.saved()["uncommitted"], [])
            self.assertAlmostEqual(self.saved()["guard"]["evaluation"]["month"]["month_spent_usd"],
                                   sum(r["usd"] for r in rows) + rule.disk_month(self.snap()["cfg"]))

    def test_unread_ledger_appends_nothing_and_keeps_coverage(self):
        self.up(A1)
        self.seed()
        b.ledger_file().write_text("{torn")
        with patch.object(live, "append") as append:
            self.assertEqual(self.run_tick(), 3)
        append.assert_not_called()
        self.assertTrue(self.saved()["uncommitted"])
        self.assertEqual(b.ledger_file().read_text(), "{torn")
        self.assertIn(live.LEDGER_UNWRITTEN, {k for k, _, _ in self.sent})

    def test_ledger_recovery_settles_deferred_alarm_and_allows_immediate_recurrence(self):
        self.up(A1)
        self.seed()
        key = live.LEDGER_UNWRITTEN
        with patch.object(live, "append", side_effect=OSError("full")), \
                patch.object(live, "TICK_T0", NOW), patch.object(live, "ALARMS_BY", 0):
            self.assertEqual(self.run_tick(), 3)
        state = self.saved()
        self.assertIn(key, state["alarms_due"])
        state.setdefault("alarms", {})[key] = NOW - 4000
        state.setdefault("alarm_ops", {})[key] = "burst-abcdefabcdef-1800"
        self.assertTrue(live.valid_state(state))
        live.save(b.state_file(False), state)
        self.assertEqual(self.run_tick(), 0)
        self.assertNotIn(key, {k for k, _, _ in self.sent})
        for field in tick.physical.ALARMS:
            self.assertNotIn(key, self.saved().get(field, {}), field)
        self.clock[0] += 60
        with patch.object(live, "append", side_effect=OSError("full again")):
            self.assertEqual(self.run_tick(), 3)
        self.assertEqual(sum(k == key for k, _, _ in self.sent), 1)

    def test_failed_replay_preserves_the_previous_alarm_stamp(self):
        self.up(A1)
        key = live.LEDGER_UNWRITTEN
        self.d.state["alarms"] = {key: NOW - 60}
        self.d.state["alarm_ops"] = {key: "burst-abcdefabcdef-1800"}
        self.assertTrue(self.seed()["writable"])
        with patch.object(live, "append", side_effect=OSError("still full")):
            self.assertEqual(self.run_tick(), 3)
        self.assertEqual(self.saved()["alarms"][key], NOW - 60)
        self.assertEqual(self.saved()["alarm_ops"][key], "burst-abcdefabcdef-1800")
        self.assertNotIn(key, {k for k, _, _ in self.sent})

    def test_torn_rows_replay_after_append_error_or_restart_before_the_handler(self):
        class Interrupted(BaseException):
            pass
        self.up(A1)
        self.up(B1)
        append = live.append
        for error in (OSError, Interrupted):
            self.seed()
            called = [0]
            def torn(path, row):
                called[0] += 1
                if called[0] == 1:
                    return append(path, row)
                with path.open("ab") as fh:
                    fh.write(json.dumps(row).encode()[:10])
                raise error("interrupted inside a row")
            with patch.object(live, "append", torn):
                if error is OSError:
                    self.assertEqual(self.run_tick(), 3)
                else:
                    with self.assertRaises(Interrupted):
                        self.run_tick()
            pending = self.saved()["uncommitted"]
            self.assertEqual(len(pending), 2)
            self.assertIsNone(b.ledger_rows()[0])   # the real strict reader sees the partial JSON
            with patch.object(live, "heal_ledger", wraps=live.heal_ledger) as heal:
                self.assertEqual(self.run_tick(), 0)
            self.assertTrue(heal.called)
            self.assertEqual(b.ledger_rows()[0], pending)
            self.assertEqual(self.saved()["uncommitted"], [])
            self.assertAlmostEqual(self.saved()["guard"]["evaluation"]["month"]["month_spent_usd"],
                                   sum(row["usd"] for row in pending) + rule.disk_month(self.snap()["cfg"]))

    def test_failed_tail_repair_keeps_pending_coverage_and_withholds_admission(self):
        self.up(A1)
        self.seed()
        def torn(path, row):
            path.write_bytes(json.dumps(row).encode()[:10])
            raise OSError("append interrupted")
        with patch.object(live, "append", torn):
            self.assertEqual(self.run_tick(), 3)
        pending, fragment, opened = self.saved()["uncommitted"], b.ledger_file().read_bytes(), Path.open
        def refused(path, mode="r", *args, **kwargs):
            if path == b.ledger_file() and mode == "rb+":
                raise PermissionError("repair refused")
            return opened(path, mode, *args, **kwargs)
        move = Mock()
        with patch.object(Path, "open", refused), patch.object(live, "append") as append:
            self.assertEqual(self.run_tick(move=move), 3)
        append.assert_not_called()
        move.assert_not_called()
        self.assertEqual((self.saved()["uncommitted"], b.ledger_file().read_bytes()), (pending, fragment))
        self.assertEqual(self.run_tick(), 0)
        self.assertEqual(b.ledger_rows()[0], pending)

    def test_complete_row_interrupted_before_newline_replays_each_interval_once(self):
        class Interrupted(BaseException):
            pass
        self.up(A1)
        self.up(B1)
        append = live.append
        for error in (OSError, Interrupted):
            for boundary, cut_at in (("before-newline", 1), ("before-newline", 2), ("after-newline", 1), ("after-newline", 2)):
                with self.subTest(error=error.__name__, boundary=boundary, row=cut_at):
                    self.seed()
                    called = [0]
                    def interrupted(path, row):
                        called[0] += 1
                        if called[0] < cut_at:
                            return append(path, row)
                        if boundary == "before-newline":
                            with path.open("ab") as fh:
                                fh.write(json.dumps(row, sort_keys=True).encode())
                        else:
                            append(path, row)
                        raise error("interrupted at the row terminator")
                    with patch.object(live, "append", interrupted):
                        if error is OSError:
                            self.assertEqual(self.run_tick(), 3)
                        else:
                            with self.assertRaises(Interrupted):
                                self.run_tick()
                    pending = self.saved()["uncommitted"]
                    self.assertEqual(len(pending), 2)
                    self.assertEqual(b.ledger_rows(), (pending[:cut_at], None))
                    self.assertEqual(self.run_tick(), 0)
                    self.assertEqual(b.ledger_rows(), (pending, None))
                    self.assertTrue(b.ledger_file().read_bytes().endswith(b"\n"))
                    self.assertEqual(self.saved()["uncommitted"], [])
                    self.assertEqual(self.run_tick(), 0)   # repeated recovery adds no duplicate coverage
                    self.assertEqual(b.ledger_rows(), (pending, None))
                    self.assertAlmostEqual(self.saved()["guard"]["evaluation"]["month"]["month_spent_usd"],
                                           sum(row["usd"] for row in pending) + rule.disk_month(self.snap()["cfg"]))

    def test_failed_complete_tail_normalization_blocks_append_and_moves(self):
        self.up(A1)
        self.up(B1)
        opened, fsync = Path.open, live.os.fsync
        for failure in ("read", "write", "fsync"):
            with self.subTest(failure=failure):
                self.seed()
                with patch.object(live, "append", side_effect=OSError("full")):
                    self.assertEqual(self.run_tick(), 3)
                pending = self.saved()["uncommitted"]
                fragment = json.dumps(pending[0], sort_keys=True).encode()
                b.ledger_file().write_bytes(fragment)
                self.assertEqual(b.ledger_rows(), ([pending[0]], None))
                def refused(path, mode="r", *args, **kwargs):
                    if failure != "fsync" and path == b.ledger_file() and mode == ("rb" if failure == "read" else "rb+"):
                        raise PermissionError("normalization refused")
                    return opened(path, mode, *args, **kwargs)
                def unsynced(fd):
                    if failure == "fsync" and os.fstat(fd).st_ino == b.ledger_file().stat().st_ino:
                        raise OSError("normalization fsync failed")
                    return fsync(fd)
                move = Mock()
                with patch.object(Path, "open", refused), patch.object(live.os, "fsync", unsynced), \
                        patch.object(live, "append") as append:
                    self.assertEqual(self.run_tick(move=move), 3)
                append.assert_not_called()
                move.assert_not_called()
                self.assertEqual(self.saved()["uncommitted"], pending)
                self.assertEqual(b.ledger_file().read_bytes(), fragment + (b"\n" if failure == "fsync" else b""))
                self.assertEqual(self.run_tick(), 0)
                self.assertEqual(b.ledger_rows(), (pending, None))

    def test_failed_append_fsync_needs_durable_idle_replay_before_clearing_coverage(self):
        self.up(A1)
        fsync = live.os.fsync
        for retry_fails in (False, True):
            with self.subTest(retry_fails=retry_fails):
                self.seed()
                durable, syncs = [b""], [0]
                def disk_sync(fd):
                    if os.path.samestat(os.fstat(fd), b.ledger_file().stat()):
                        syncs[0] += 1
                        if syncs[0] == 1 or retry_fails:
                            raise OSError("ledger fsync failed")
                        fsync(fd)
                        durable[0] = b.ledger_file().read_bytes()
                    else:
                        fsync(fd)
                with patch.object(live.os, "fsync", disk_sync):
                    self.assertEqual(self.run_tick(), 3)   # production append flushed the row before fsync failed
                    pending = self.saved()["uncommitted"]
                    self.assertEqual(len(pending), 1)
                    self.assertEqual(b.ledger_rows(), (pending, None))
                    self.assertTrue(b.ledger_file().read_bytes().endswith(b"\n"))
                    move = Mock()
                    with patch.object(live, "append", wraps=live.append) as append:
                        self.assertEqual(self.run_tick(move=move), 3 if retry_fails else 0)
                    append.assert_not_called()   # no new interval; the complete row already covers it
                    self.assertEqual(move.call_count, 0 if retry_fails else 1)
                    self.assertEqual(self.saved()["uncommitted"], pending if retry_fails else [])
                self.assertEqual(syncs[0], 2)
                # Lose only unsynced ledger bytes, while keeping the atomically synced journal.
                b.ledger_file().write_bytes(durable[0])
                self.assertEqual(self.run_tick(), 0)
                self.assertEqual(b.ledger_rows(), (pending, None))
                self.assertEqual(self.saved()["uncommitted"], [])

    def test_tail_keeps_new_credit_freeze_requests_notices_and_source_ages(self):
        self.seed()
        def changed(decision, ev, writer):
            self.clock[0] += 95
            gcp = copy.deepcopy(self.d.f.gcp)
            gcp["freeze_starts"] = True
            gcp["accounts"]["A"]["observed_at"] = NOW + 60
            gcp["accounts"]["A"]["credit_usd"] = 1
            (self.cfgd / "ci-budgets.json").write_text(json.dumps({"gcp": gcp}))
            writer.state["requests"]["fast-2"] = NOW + 90
            writer.state["guard_stops"][B2] = NOW + 90
            writer.state["guard"]["notices"] = notices.empty()
            writer.state["guard"]["notices"]["accounts"]["B"]["trip"] = {
                "at": NOW + 90, "net_usd": 1, "published_at": NOW + 90, "interval_start": NOW - 60}
            self.assertTrue(writer.keep())
        self.assertEqual(self.run_tick(move=changed), 0)
        state, g = self.saved(), self.saved()["guard"]
        self.assertEqual((state["requests"], state["guard_stops"]), ({B1: NOW + 90}, {B2: NOW + 90}))
        self.assertTrue(g["evaluation"]["freeze_starts"])
        self.assertEqual(g["evaluation"]["accounts"]["A"]["credit_observed_at"], NOW + 60)
        self.assertTrue(g["evaluation"]["accounts"]["B"]["tripped"])
        self.assertEqual(g["evaluation"]["vm_observed_at"], NOW)
        self.assertTrue(all(o["at"] == NOW for o in g["observations"].values()))

    def test_tail_disarm_is_off_without_a_map_alarm(self):
        self.seed()
        def disarm(*_):
            arm = dict(self.d.arm, armed=False)
            (self.cfgd / "burst-arm.json").write_text(json.dumps(arm))
        self.assertEqual(self.run_tick(move=disarm), 0)
        self.assertFalse(self.saved()["guard"]["evaluation"]["armed"])
        self.assertFalse(any("map" in key for key, _, _ in self.sent))

    def test_tail_samples_time_after_slow_inputs_and_prices_without_rebilling(self):
        snap = self.seed()
        ev, inputs, prices = self.gather(snap), b.inputs, tick.nodes.load_dated_prices
        def slow_inputs(*args):
            got = inputs(*args)
            self.clock[0] += 45
            return got
        def slow_prices(*args):
            got = prices(*args)
            self.clock[0] += 46
            return got
        with patch.object(b, "inputs", slow_inputs), patch.object(tick.nodes, "load_dated_prices", slow_prices), \
                patch.object(tick.decide.burst_bill, "charge", wraps=tick.decide.burst_bill.charge) as charge:
            self.assertEqual(tick.run(b, self.args, snap, ev=ev, clock=lambda: self.clock[0]), 0)
        self.assertEqual(charge.call_count, 1)
        state = self.saved()
        self.assertEqual((state["rule"]["last_tick"], state["guard"]["evaluation"]["as_of"]), (NOW, NOW + 91))
        self.assertEqual(state["guard"]["evaluation"]["vm_observed_at"], NOW)
        self.assertTrue(all(a["hold"] for a in state["guard"]["evaluation"]["accounts"].values()))

    def test_tail_keeps_derived_queue_faults_until_replacement_evidence_succeeds(self):
        for malformed in ("missing-created", "bad-created", "stale"):
            with self.subTest(malformed=malformed):
                def gathered(snap):
                    ev = self.gather(snap, jobs=1)
                    self.assertIsNone(ev["queue_why"])
                    if malformed == "stale":
                        ev["raw_parts"]["at"] = NOW - 3600
                    else:
                        job = ev["raw_parts"]["jobs"][0]
                        job.pop("age_s", None)
                        if malformed == "bad-created":
                            job["created_at"] = "unread"
                    return ev
                snap = self.seed()
                ev = gathered(snap)
                decision = tick.decide.decide(snap, ev, NOW)
                self.assertIn("queue-unread", {code for code, _ in decision["faults"]})
                self.sent.clear()
                self.assertEqual(tick.run(b, self.args, snap, ev=ev, clock=lambda: self.clock[0]), 3)
                state = self.saved()
                self.assertIn("queue-unread", state["guard"]["evaluation"]["faults"])
                key = tick.FAULT + "queue-unread"
                self.assertNotIn(key, {k for k, _, _ in self.sent})   # one missed read is no alarm yet
                self.assertEqual(state["unread_since"], NOW)
                live.save(b.state_file(False), dict(state, unread_since=NOW - 900))
                snap = live.snapshot(b, self.args, True)
                self.assertEqual(tick.run(b, self.args, snap, ev=gathered(snap), clock=lambda: self.clock[0]), 3)
                state = self.saved()
                self.assertIn(key, state["alarms"])
                self.assertIn(key, {k for k, _, _ in self.sent})
                self.assertEqual(self.run_tick(), 0)   # a new successful queue read settles the fault
                self.assertNotIn("queue-unread", self.saved()["guard"]["evaluation"]["faults"])
                self.assertNotIn("unread_since", self.saved())
                for field in tick.physical.ALARMS:
                    self.assertNotIn(key, self.saved().get(field, {}))

    def test_tail_never_overwrites_a_changed_journal_or_bad_state(self):
        self.up(A1)
        self.seed()
        def changed(*_):
            saved = self.saved()
            saved["guard_stops"][A1] = NOW
            b.state_file(False).write_text(json.dumps(saved))
        self.assertEqual(self.run_tick(move=changed), 3)
        self.assertEqual(self.saved()["guard_stops"], {A1: NOW})
        self.assertIn(A1, next(body for key, body, _ in self.sent if key == tick.FAULT + "tail-unread"))
        for bad in ("{bad", '{"guard": null}'):
            snap = self.seed(state=bad)
            before = b.state_file(False).read_bytes()
            self.assertEqual(self.run_tick(snap), 3)
            self.assertEqual(b.state_file(False).read_bytes(), before)

    def test_fault_alarm_repeats_hourly_and_settles_on_repair(self):
        self.seed(budgets="{bad")
        self.assertEqual(self.run_tick(), 3)
        first = len(self.sent)
        self.assertGreater(first, 0)
        self.run_tick()
        self.assertEqual(len(self.sent), first)
        self.clock[0] += 3600
        self.run_tick()
        self.assertGreater(len(self.sent), first)
        (self.cfgd / "ci-budgets.json").write_text(json.dumps({"gcp": self.d.f.gcp}))
        self.run_tick()
        self.assertFalse(any(k.startswith(tick.FAULT) for k in self.saved().get("alarms", {})))

    def test_repaired_side_fault_is_settled_before_an_immediate_recurrence(self):
        self.seed(state="{bad")
        self.assertEqual(self.run_tick(), 3)
        count = sum(key == tick.FAULT + "state-unread" for key, _, _ in self.sent)
        self.assertEqual(count, 1)
        self.seed()
        self.assertEqual(self.run_tick(), 0)
        side = json.loads((self.state_d / "burst-alarms.json").read_text())
        self.assertNotIn(tick.FAULT + "state-unread", side["alarms"])
        self.seed(state="{bad")
        self.run_tick()
        self.assertEqual(sum(key == tick.FAULT + "state-unread" for key, _, _ in self.sent), 2)

    def test_fault_gather_is_readonly_and_its_private_alarm_names_the_vm_left_up(self):
        self.up(A1)
        snap = self.seed(state="{bad")
        ev = self.gather(snap)
        with patch.object(tick.evidence, "gather", return_value=ev) as gather:
            self.assertEqual(tick.run(b, self.args, snap, clock=lambda: NOW), 3)
        self.assertTrue(gather.call_args.kwargs["readonly"])
        self.assertIn(A1, next(body for key, body, _ in self.sent if key == tick.FAULT + "state-unread"))

    def test_exceptions_and_fault_snapshots_alarm_without_assuming_policy_fields(self):
        snap = self.seed()
        with patch.object(tick.decide, "decide", side_effect=RuntimeError("broken evidence")):
            self.assertEqual(self.run_tick(snap), 3)
        self.assertIn(tick.FAULT + "exception", {k for k, _, _ in self.sent})
        snap.update(mode="fault", writable=False, view=None, policy={"why": []}, faults=[("inputs-unread", "depth")])
        self.assertEqual(tick.run(b, self.args, snap, clock=lambda: self.clock[0]), 3)
        self.assertIn(tick.FAULT + "inputs-unread", {k for k, _, _ in self.sent})

    def test_away_machines_alarm_disarm_and_forget_by_physical_identity(self):
        self.up(B1)
        self.d.state["bill"]["running"] = [B1]
        self.d.state["bill"]["off"].pop(B1)
        cfg = dict(self.d.config, vms=[v for v in self.d.config["vms"] if rule.where(v) != B1])
        snap = self.seed(config=cfg)
        self.run_tick(snap)
        self.assertIn(tick.UNLISTED + B1, {k for k, _, _ in self.sent})
        saved = self.saved()
        # Neither the map, config, observations nor an open request must be needed to find a retained bill's machine.
        snap = self.snap(config=cfg, state=saved)
        snap["arm"]["guard"]["map"]["vms"].pop(B1)
        snap["state"]["guard"]["observations"].pop(B1, None)
        self.assertEqual(rule.where(live.guarded_machines(snap)[B1]), B1)
        with patch.object(live, "snapshot", return_value=snap), patch.object(b, "statuses_of", self.fake_statuses_of):
            self.assertEqual(live.disarm_guarded(b, self.args, False), 2)
        self.assertTrue(json.loads((self.cfgd / "burst-arm.json").read_text())["armed"])
        notes = tick.fault_notes([], {"accounts": {}, "vms": {B1: {"at": None, "listed": True}}}, saved)
        self.assertIn(tick.UNLISTED + B1, notes)
        self.assertIn("guard never read: " + B1, notes)
        saved.setdefault("alarms", {})[tick.YARD_OWED + B1] = NOW
        gone = tick.physical.forget(saved, B1)
        self.assertNotIn(tick.YARD_OWED + B1, gone["alarms"])
        self.assertNotIn(tick.UNLISTED + B1, gone.get("alarms", {}))
        self.assertNotIn(tick.UNLISTED + B1, gone.get("alarms_due", {}))

    def test_yard_owed_alarm_is_in_the_debt_dropping_journal(self):
        self.d.f.gcp["yard"] = [base.base.YARD, B1]
        self.d.state["bill"]["owed"] = {B1: [NOW - 9000, NOW - 5000]}
        self.prices_file.unlink()
        self.seed()
        keep, found = live.keep, []
        def checked(path, obj):
            if path == b.state_file(False) and not (obj["bill"].get("owed") or {}).get(B1):
                self.assertTrue(tick.YARD_OWED + B1 in obj.get("alarms_due", {}) or
                                tick.YARD_OWED + B1 in obj.get("alarms", {}))
                found.append(True)
            return keep(path, obj)
        with patch.object(live, "keep", checked):
            self.run_tick()
        self.assertTrue(found)

    def owe(self, *wheres):
        """The state owes unpriced time of WHERES, which the yard's list names from now on."""
        state = self.saved()
        state["bill"]["owed"] = {w: [NOW - 9000, NOW - 5000 + len(self.sent)] for w in wheres}
        live.save(b.state_file(False), state)
        gcp = json.loads((self.cfgd / "ci-budgets.json").read_text())["gcp"]
        gcp["yard"] = sorted({*gcp["yard"], *wheres})
        (self.cfgd / "ci-budgets.json").write_text(json.dumps({"gcp": gcp}))

    def owed(self):
        return [(key, now) for key, _, now in self.sent if key.startswith(tick.YARD_OWED)]

    def test_each_yard_debt_is_said_whatever_was_sent_or_refused_before_it(self):
        self.prices_file.unlink()
        self.seed()
        self.owe(B1)
        self.run_tick()
        self.clock[0] += 600
        self.owe(B2)
        self.run_tick()
        self.assertEqual(self.owed(), [(tick.YARD_OWED + B1, NOW), (tick.YARD_OWED + B2, NOW + 600)])
        self.assertFalse(self.saved()["bill"].get("owed"))
        # another debt of a machine already said: held for its hour, and over a logbook that refuses the repeat
        self.owe(B1)
        self.run_tick()
        self.assertEqual(len(self.owed()), 2)
        self.clock[0], self.refused = NOW + 7200, True
        self.run_tick()
        self.assertIn(tick.YARD_OWED + B1, self.saved()["alarms_due"])
        self.refused = False
        self.run_tick()
        self.assertEqual(self.owed()[2:], [(tick.YARD_OWED + B1, NOW + 7200)])
        self.assertNotIn(tick.YARD_OWED + B1, self.saved()["alarms_due"])

    def test_an_unsent_yard_debt_is_joined_by_the_next_one_of_its_machine(self):
        state, key = {"alarms_due": {tick.YARD_OWED + B1: "first debt"}}, tick.YARD_OWED + B1
        for _ in range(2):
            tick._queue(state, [("yard-owed", B1 + " second debt")], None, {}, None, NOW)
        self.assertEqual(state["alarms_due"][key].count("first debt"), 1)
        self.assertEqual(state["alarms_due"][key].count("second debt"), 1)

    def test_a_torn_row_the_journal_never_held_stays_over_every_tick(self):
        self.up(A1)
        self.seed()
        torn = json.dumps({"at": NOW - 90000, "from": NOW - 93600, "seconds": 3600, "usd": 250.0, "vm": B1})[:-3]
        b.ledger_file().write_text(torn)
        for _ in range(3):   # from the second tick on the state holds rows of its own, none of them this one
            self.assertEqual(self.run_tick(), 3)
            self.clock[0] += 60
            self.assertEqual(b.ledger_file().read_text(), torn)
            self.assertTrue(self.saved()["uncommitted"])
            self.assertIn("ledger-unread", self.saved()["guard"]["evaluation"]["faults"])

    def test_a_whole_row_with_no_newline_and_no_journal_is_ended_before_the_append(self):
        self.up(A1)
        self.seed()
        row = {"at": NOW - 90000, "from": NOW - 93600, "seconds": 3600, "usd": 1.0, "vm": B1}
        b.ledger_file().write_text(json.dumps(row, sort_keys=True))
        self.assertEqual(self.run_tick(), 0)
        rows, why = b.ledger_rows()
        self.assertEqual((rows[0], len(rows), why), (row, 2, None))

    def test_ceiling_warnings_repeat_as_the_legacy_tick_has_them(self):
        month = rule.month_of(NOW)
        for usd, up, counts in ((300, True, (1, 0)), (400, False, (1, 1)), (400, True, (1, 3))):
            with self.subTest(usd=usd, up=up):
                self.sent.clear()
                if up:
                    self.up(A1)
                else:
                    self.by_where.pop(A1, None)
                self.clock[0] = NOW
                self.seed()
                statuses = {A1: {"status": "RUNNING" if up else "TERMINATED"}}
                writer = tick.Writer.__new__(tick.Writer)
                writer.state, writer.keep = {}, lambda: True
                for hour in range(3):
                    now = NOW + 3600 * hour
                    tick._queue(writer.state, [], {"month": {"enforced": True, "month_spent_usd": usd, "ceiling_usd": 350},
                                                  "vms": {}},
                                statuses, True, now)
                    tick._send_alarms(b, writer, bool(tick._up(statuses)), lambda now=now: now)
                self.assertEqual(tuple(sum(k == "%s budget %d%%" % (month, bar) for k, _, _ in self.sent)
                                       for bar in (80, 100)), counts)

    def test_a_fault_only_the_tail_sees_pages_hourly(self):
        self.up(A1)
        self.seed()
        def slow(*_):
            self.clock[0] += 95   # the describes are over 90 s old at the tail, and fresh at the next tick's start
            gcp = dict(self.d.f.gcp, accounts={"A": {}})
            (self.cfgd / "ci-budgets.json").write_text(json.dumps({"gcp": gcp}))
        for _ in range(4):
            (self.cfgd / "ci-budgets.json").write_text(json.dumps({"gcp": self.d.f.gcp}))
            self.assertEqual(self.run_tick(move=slow), 3)
        self.assertTrue(self.sent)
        keys = [key for key, _, _ in self.sent]
        self.assertEqual(len(keys), len(set(keys)), keys)

    def test_side_alarms_wait_past_the_ticks_bar(self):
        self.seed(state="{bad", budgets="{bad")
        with patch.object(live, "TICK_T0", NOW - live.ALARMS_BY):
            self.assertEqual(self.run_tick(), 3)
            self.assertEqual(self.sent, [])
        with patch.object(live, "TICK_T0", NOW - live.ALARMS_BY + 1):
            self.assertEqual(self.run_tick(), 3)
        self.assertTrue(self.sent)

    def test_the_owners_freeze_is_silent_and_a_stop_under_it_pages_at_once(self):
        self.d.f.gcp["freeze_starts"] = True
        self.seed()
        for _ in range(3):
            self.assertEqual(self.run_tick(), 0)
            self.clock[0] += 3600
        self.assertTrue(self.saved()["guard"]["evaluation"]["accounts"]["A"]["hold"])
        self.assertEqual(self.sent, [])

    def test_an_account_that_worsens_pages_at_once_and_settles_its_old_level(self):
        state = {}
        writer = tick.Writer.__new__(tick.Writer)
        writer.state, writer.keep = state, lambda: True
        for n, (level, code) in enumerate((("run", "floor-margin"), ("drain", "drain-floor"), ("stop", "stop-floor"))):
            now = NOW + 60 * n
            tick._queue(state, [], {"accounts": {"A": {"state": level, "hold": True, "why": [(code, "text")]}}, "vms": {}},
                        {}, True, now)
            tick._send_alarms(b, writer, False, lambda now=now: now)
        self.assertEqual([k for k, _, _ in self.sent], [tick.ACCOUNT + "A " + w for w in ("hold", "drain", "stop")])
        self.assertEqual(list(state["alarms"]), [tick.ACCOUNT + "A stop"])

    def test_a_passing_missed_describe_is_silent_and_a_lasting_one_pages(self):
        self.up(A1)
        self.seed()
        seen = self.by_where[A1]
        for n in range(6):
            self.by_where[A1] = None if n % 2 else seen
            self.assertEqual(self.run_tick(), 3 if n % 2 else 0)
            self.clock[0] += 60
        self.assertEqual(self.sent, [])
        self.by_where[A1] = None
        for _ in range(17):
            self.run_tick()
            self.clock[0] += 60
        self.assertEqual({k for k, _, _ in self.sent}, {tick.FAULT + "describe-unread", tick.ACCOUNT + "A drain"})
        self.assertEqual(len(self.sent), 2)

    def missed(self, ticks, describe, queue):
        """TICKS ticks a minute apart; DESCRIBE(n) and QUEUE(n) say whether tick n misses that read."""
        seen = self.by_where[A1]
        for n in range(ticks):
            self.by_where[A1] = None if describe(n) else seen
            snap = live.snapshot(b, self.args, True)
            ev = self.gather(snap)
            if queue(n):
                ev["raw_parts"]["at"] = self.clock[0] - 3600
            tick.run(b, self.args, snap, ev=ev, clock=lambda: self.clock[0])
            self.clock[0] += 60
        return [key for key, _, _ in self.sent if key in {tick.FAULT + code for code in tick.UNREAD}]

    def test_a_read_long_down_lets_no_passing_miss_of_the_other_page(self):
        now_and_then, always = (lambda n: n >= 18 and n % 2 == 0), (lambda n: True)
        for down, describe, queue in (("describe-unread", always, now_and_then), ("queue-unread", now_and_then, always)):
            with self.subTest(down=down):
                self.clock[0] = NOW
                self.sent.clear()
                self.up(A1)
                self.seed()
                self.assertEqual(self.missed(30, describe, queue), [tick.FAULT + down])

    def test_passing_misses_that_alternate_never_page(self):
        self.up(A1)
        self.seed()
        self.assertEqual(self.missed(30, lambda n: n % 2 == 0, lambda n: n % 2 == 1), [])

    def test_each_read_has_its_own_clock_and_an_odd_one_starts_anew(self):
        state = {"unread_since": "odd", "describe_unread_since": NOW - 900}
        self.assertTrue(tick._waits(state, "queue-unread", NOW))
        self.assertFalse(tick._waits(state, "describe-unread", NOW))
        self.assertFalse(tick._waits(state, "budget", NOW))
        tick._clocks(state, {"queue-unread"}, NOW)
        self.assertEqual(state, {"unread_since": NOW})

    def test_a_machines_fault_files_silent_and_once_and_the_guards_own_mention_hourly(self):
        self.seed(budgets="{bad")
        state = self.saved()
        state.setdefault("alarms_due", {})["start failed: fast-2"] = "no runner came online"
        live.save(b.state_file(False), state)
        self.run_tick()
        self.assertEqual(self.roads.pop("start failed: fast-2"), (False, False))
        self.assertNotIn("start failed: fast-2", self.saved()["alarms_due"])
        self.assertTrue(self.roads)
        self.assertEqual({road for key, road in self.roads.items() if not tick.CEILING.fullmatch(key)}, {(True, True)})

    def test_cutover_mutes_only_ceiling_alarms(self):
        self.d.config["month_ceiling_usd"] = 1
        self.d.arm["guard"]["cutover"] = self.d.f.gcp["cutover"] = True
        ceiling = "%s budget 100%%" % rule.month_of(NOW)
        self.d.state["alarms"] = {ceiling: NOW - 4000}
        self.d.state["alarms_due"] = {ceiling: "old ceiling"}
        self.d.state["alarms_due"]["2025-01 budget 80%"] = "deferred old month"
        self.seed()
        b.ledger_file().write_text("{torn")
        self.run_tick()
        self.assertNotIn(ceiling, self.saved()["alarms"])
        self.assertNotIn(ceiling, {k for k, _, _ in self.sent})
        self.assertNotIn("2025-01 budget 80%", {k for k, _, _ in self.sent})
        self.assertIn(live.LEDGER_UNWRITTEN, {k for k, _, _ in self.sent})

    def test_config_loss_keeps_last_good_cache_including_a_fully_yard_filtered_one(self):
        for all_yard in (False, True):
            if all_yard:
                self.d.f.gcp["yard"] = [base.base.YARD, A1, B1, B2]
            self.seed()
            self.run_tick()
            previous = self.saved()["guard"]["last_cfg"]
            b.config_path(self.args).write_text("{bad")
            self.assertEqual(self.run_tick(), 3)
            self.assertEqual(self.saved()["guard"]["last_cfg"], previous)
            self.assertEqual(bool(previous["vms"]), not all_yard)

    def test_rejected_flag_or_duplicate_config_cannot_replace_the_cached_roster(self):
        self.up(B1)
        self.d.config["prices_file"] = str(self.prices_file)
        self.d.state["guard"]["last_cfg"]["prices_file"] = str(self.prices_file)
        drift = "price-drift %s %s" % (B1, base.MT)
        self.d.state["guard"]["saved"]["B"]["since"][drift] = 1.6025
        rejected = self.state_d / "rejected.tsv"
        for duplicate in (False, True):
            base.base.write_prices(self.prices_file, [("c4a", "us-east5", 0.2)], NOW - 60)
            base.base.write_prices(rejected, [("c4a", "us-east5", 0.01)], NOW - 60)
            self.seed()
            previous = copy.deepcopy(self.d.state["guard"]["last_cfg"])
            def changed(*_):
                cfg = copy.deepcopy(self.d.config)
                cfg["vms"] = cfg["vms"][1:]
                cfg["prices_file"] = str(rejected)
                cfg["spend_guard"] = True if duplicate else "true"
                text = json.dumps(cfg)
                if duplicate:
                    text = text.replace('"spend_guard": true', '"spend_guard": true, "spend_guard": true')
                b.config_path(self.args).write_text(text)
            with patch.object(tick.nodes, "load_dated_prices", wraps=tick.nodes.load_dated_prices) as prices:
                self.assertEqual(self.run_tick(move=changed), 3)
            self.assertNotIn(rejected, [call.args[0] for call in prices.call_args_list])
            self.assertIn("config-unread", self.saved()["guard"]["evaluation"]["faults"])
            self.assertEqual(self.saved()["guard"]["last_cfg"], previous)
            self.assertAlmostEqual(self.saved()["guard"]["saved"]["B"]["since"][drift], 1.6025)
            b.config_path(self.args).write_text(json.dumps(self.d.config))
            self.prices_file.unlink()
            self.assertEqual(self.run_tick(), 0)
            account = self.saved()["guard"]["evaluation"]["accounts"]["B"]
            self.assertEqual((account["state"], account["hold"]), ("drain", True))
            self.assertIn("price-drift", account["reasons"])

    def test_misfiled_yard_list_preserves_every_vm_clock_through_tail(self):
        since = self.d.state["guard"]["saved"]["B"]["since"]
        clocks = {"price-drift %s %s" % (B1, base.MT): 1.2, "vm-unread " + B1: NOW - 800,
                  "rate-stale " + B1: NOW - 850, "reviewed " + B1: NOW - 900}
        since.update(clocks)
        self.seed(budgets={"gcp": self.d.f.gcp, "yards": [B1]})
        self.run_tick()
        saved = self.saved()["guard"]["saved"]["B"]["since"]
        self.assertEqual({k: saved.get(k) for k in clocks}, clocks)


for name in [n for n in dir(base.Decide) if n.startswith("test_") and n not in vars(Tick)]:
    setattr(Tick, name, None)

if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
