#!/usr/bin/env python3
"""lighthouse's lib/burst_guard.py: the state by `where` and back, over renames, swaps, replacements and removals, and what
the first import refuses. Made-up projects and VMs.
    python3 modules/lighthouse/tests/burst_guard_test.py"""
import copy
import json
import os
import re
import sys
import unittest

LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib")
sys.path.insert(0, LIB)
import burst as rule  # noqa: E402
import burst_guard as guard  # noqa: E402
import burst_live as live  # noqa: E402

NOW = 1800000000.0
W1, W2, W3 = "example-pa/us-east5-a/fast-1", "example-pa/us-east5-a/fast-2", "example-pb/us-east5-b/fast-1"
OTHERS = {   # what of the state and its rule holds no VM: runner names, alarm texts, bills, clocks and history
    "state": {"seen", "alarms", "alarm_ops", "alarms_due", "bill", "uncommitted", "rule", "guard_stops", "unread_since",
              "gh_budget_since", "queue_partial_since",
              "where", "guard"},   # the form's own marks and records, by machine already
    "rule": {"last_tick", "last_start_at", "need_hist"}}


def vms(**places):
    return [dict(zip(("project", "zone", "instance"), w.split("/")), name=n) for n, w in places.items()]


def field(key, *names):
    """KEY's entries for NAMES, each value its owner's place in NAMES, so a case sees whose it is."""
    value = (lambda i: {"at": NOW - i, "runners": ["r%d" % i]}) if key == "units" else (lambda i: NOW - i)
    return list(names) if key in guard.LISTS else {n: value(i) for i, n in enumerate(names)}


def state(*names, **places):
    """A state by name that holds NAMES in every field there is, as the last tick over PLACES left it."""
    out = {k: field(k, *names) for k in guard.FIELDS["state"]}
    return dict(out, rule=dict({k: field(k, *names) for k in guard.FIELDS["rule"]}, last_tick=NOW, need_hist=[[NOW, 8]]),
                seen={"fast-1-r1": NOW}, bill={"at": NOW, "where": places}, uncommitted=[])


def held(s):
    """{field: its VMs} of S, the rule's too."""
    return {k: sorted(s.get(k, s["rule"].get(k, ()))) for keys in guard.FIELDS.values() for k in keys}


def every(*names):
    return {k: sorted(names) for keys in guard.FIELDS.values() for k in keys}


class Guard(unittest.TestCase):
    def saved(self, **places):
        return guard.adopt(state(*places, **places), places)

    def through(self, saved, **places):
        """One tick over PLACES that changes nothing, its save through the file's JSON."""
        view, binding = guard.load(saved, vms(**places))
        return view, json.loads(json.dumps(guard.save(view, binding)))

    def test_a_round_trip_loses_nothing_and_changes_no_input(self):
        legacy = state("a", "b", a=W1, b=W2)
        first = copy.deepcopy(legacy)
        saved = guard.adopt(legacy, {"a": W1, "b": W2})
        self.assertEqual(legacy, first)
        self.assertEqual(held(saved), every(W1, W2))
        self.assertEqual((saved["where"], saved["seen"], saved["bill"]), ({"a": W1, "b": W2}, legacy["seen"], legacy["bill"]))
        kept = copy.deepcopy(saved)
        view, again = self.through(saved, a=W1, b=W2)
        self.assertEqual((view, again, saved), (legacy, kept, kept))
        self.assertTrue(live.valid_state(view) and live.valid_state(saved))

    def test_a_rename_and_a_swap_keep_each_machines_own(self):
        view, saved = self.through(self.saved(a=W1, b=W2), z=W1, b=W2)
        self.assertEqual(held(view), every("z", "b"))
        self.assertEqual((view["requests"], view["rule"]["draining"]), ({"z": NOW, "b": NOW - 1},) * 2)
        self.assertEqual(held(saved), every(W1, W2))
        view, saved = self.through(saved, z=W2, b=W1)
        self.assertEqual((view["requests"], view["held_restarts"]), ({"b": NOW, "z": NOW - 1},) * 2)
        self.assertEqual(saved["requests"], {W1: NOW, W2: NOW - 1})

    def test_a_replacement_inherits_nothing_and_the_old_request_stays_open(self):
        view, saved = self.through(self.saved(a=W1, b=W2), a=W3, b=W2)
        self.assertEqual(held(view), every("b"))
        self.assertEqual(saved["requests"], {W1: NOW, W2: NOW - 1})
        view, binding = guard.load(saved, vms(a=W3, b=W2))
        self.assertEqual(binding.away["state"]["requests"], {W1: NOW})
        view["requests"]["a"], view["rule"] = NOW + 60, {"held": ["a"]}   # judge() builds its rule state anew
        saved = guard.save(view, binding)
        self.assertEqual(saved["requests"], {W1: NOW, W2: NOW - 1, W3: NOW + 60})
        self.assertEqual((saved["rule"]["held"], saved["rule"]["draining"]), ([W3, W1], {W1: NOW}))
        view, _ = guard.load(saved, vms(a=W3, b=W2, old=W1))   # both listed: each its own
        self.assertEqual(view["requests"], {"old": NOW, "b": NOW - 1, "a": NOW + 60})
        self.assertEqual((sorted(view["rule"]["held"]), view["rule"]["draining"]), (["a", "old"], {"old": NOW}))

    def test_a_name_removed_and_used_again_starts_clean(self):
        view, saved = self.through(self.saved(a=W1, b=W2), b=W2)
        self.assertEqual((held(view), held(saved)), (every("b"), every(W1, W2)))
        view, saved = self.through(saved, b=W2, a=W3)
        self.assertEqual((held(view), held(saved)), (every("b"), every(W1, W2)))
        self.assertEqual(held(self.through(saved, a=W1)[0]), every("a"))

    def test_every_save_of_a_tick_goes_through_one_binding(self):
        view, binding = guard.load(self.saved(a=W1, b=W2), vms(a=W1))
        once = guard.save(view, binding)
        self.assertEqual(guard.save(view, binding), once)
        with self.assertRaises(TypeError):
            binding.places["b"] = W2
        del view["requests"]["a"], view["calloff_waits"]   # settled by the tick: gone, and the other machine's kept
        self.assertEqual([guard.save(view, binding)[k] for k in ("requests", "calloff_waits")], [{W2: NOW - 1}] * 2)
        view["dead"]["stranger"] = NOW
        with self.assertRaisesRegex(ValueError, "dead: no machine is bound to stranger"):
            guard.save(view, binding)

    def test_an_alarm_is_settled_when_its_name_changes_machine(self):
        before = self.saved(a=W1, b=W2)
        keys = [live.DRAIN_STUCK + "a", live.UNPRICED_DRAIN + ": a", live.DRAIN_STUCK + "z", live.HELD_CALLOFF + "b", live.GH_BUDGET]
        before.update(alarms=dict.fromkeys(keys, NOW), alarm_ops=dict.fromkeys(keys, "burst-0123456789ab-1"),
                      alarms_due=dict.fromkeys(keys, "words"))
        for places, left in (({"a": W1, "b": W2}, keys), ({"z": W1, "b": W2}, keys[3:]), ({"a": W3, "b": W2}, keys[2:]),
                             ({"b": W2}, keys[2:])):
            view, saved = self.through(before, **places)
            for s in (view, saved):
                self.assertEqual([sorted(s[f]) for f in guard.ALARMS], [sorted(left)] * 3, places)

    def test_what_does_not_read_or_names_a_machine_twice_is_refused(self):
        saved = self.saved(a=W1)
        for bad, words in ((state("a", a=W1), "not kept by where"), (dict(saved, where={"a": W1, "b": W1}), "twice"),
                           (dict(saved, where={"a": "fast-1"}), "no project/zone/instance"),
                           (dict(saved, dead={"a": NOW}), "dead holds a by name"), (dict(saved, dead=[W1]), "dead does not read"),
                           (dict(saved, keeping=[[W1]]), "keeping does not read"), (dict(saved, rule=[]), "rule is no object"),
                           (dict(saved, alarms=[live.DRAIN_STUCK + "a"]), "alarms does not read")):
            with self.assertRaisesRegex(ValueError, words):
                guard.load(bad, vms(a=W1))
        with self.assertRaisesRegex(ValueError, "the config: .* twice"):
            guard.load(saved, vms(a=W1, b=W1))

    def test_the_first_import_takes_proved_names_alone(self):
        old = state("a", "b", a=W1, b=W2)
        self.assertEqual(held(guard.adopt(old, {"z": W1, "b": W2, "new": W3})), every(W1, W2))   # renamed since
        for s, inventory, words in (
                (old, {"a": W1}, "b was %s at the last tick, which the inventory does not list" % W2),
                (old, {"a": W2, "b": W1}, "a was %s at the last tick and is %s" % (W1, W2)),
                (old, {"a": W3, "z": W1, "b": W2}, "a was %s at the last tick and is %s" % (W1, W3)),
                (old, {"a": W1, "b": W2, "c": W2}, "the inventory: .* twice"),
                (state("a", a=W1, b=W1), {"a": W1}, "bill.where: .* twice"),
                (dict(old, bill={}), {"a": W1, "b": W2}, "requests holds a, b, which no tick has billed"),
                (dict(old, guard_stops={}), {"a": W1, "b": W2}, "no guard has kept"),
                (guard.adopt(old, {"a": W1, "b": W2}), {"a": W1, "b": W2}, "no guard has kept")):
            with self.assertRaisesRegex(ValueError, words):
                guard.adopt(s, inventory)
        gone = {k: field(k, "a", "gone") for k in guard.READINGS}   # an old reading of a VM long removed bars nothing
        self.assertEqual(held(guard.adopt(dict(state("a", a=W1), **gone), {"a": W1})), every(W1))

    def test_forget_settles_one_machine_whole(self):
        alarms = {f: {live.DRAIN_STUCK + "a": NOW, live.DRAIN_STUCK + "b": NOW, live.GH_BUDGET: NOW} for f in guard.ALARMS}
        saved = dict(self.saved(a=W1, b=W2), guard_stops={W1: NOW, W2: NOW}, **alarms)
        left = guard.forget(saved, W1)
        for f in guard.ALARMS:   # a machine rebuilt there, under the same name, sends its own
            self.assertEqual(sorted(left[f]), sorted([live.DRAIN_STUCK + "b", live.GH_BUDGET]), f)
        for bad in ((state("a", a=W1), W1), (saved, "a")):
            with self.assertRaisesRegex(ValueError, "kept by where, and a project/zone/instance"):
                guard.forget(*bad)
        self.assertEqual((held(left), left["guard_stops"]), (every(W2), {W2: NOW}))
        self.assertEqual(held(saved), every(W1, W2))

    def test_every_field_that_holds_a_vm_is_known(self):
        """A field added to burst's state or its rule's lands in FIELDS or in OTHERS, and an alarm of a VM ends in its name."""
        text = {}
        for f in ("burst_live.py", "burst.py"):
            with open(os.path.join(LIB, f), encoding="utf-8") as src:
                text[f] = src.read()
        use = r'(?<![\w.])(?:%s)(?:\.(?:get|setdefault|pop)\(|\[)"(\w+)"'
        found = {"state": set(re.findall(use % "state", text["burst_live.py"])),   # in burst.py `state` is the rule's
                 "rule": set(re.findall(use % r"rstate|verdict\.state|v\.state", text["burst_live.py"]))
                 | set(re.findall(use % r"state|v\.state", text["burst.py"]))}
        for part, keys in found.items():
            self.assertGreater(len(keys & set(guard.FIELDS[part])), 12, part)
            self.assertEqual(keys - set(guard.FIELDS[part]) - OTHERS[part], set(), part)
        named = set(re.findall(r'(?:queue_alarm|settled)\(state, ([^,()]+?) \+ n\b', text["burst_live.py"]))
        self.assertIn("DRAIN_STUCK", named)
        for words in named:
            last = words.rsplit(" + ", 1)[-1]
            self.assertTrue((last.strip('"') if '"' in last else getattr(live, last)).endswith(": "), words)

    def test_adoption_still_fails_and_burst_keeps_its_state_by_name(self):
        """No marker, today's arm record: no caller reads or writes the state by `where`, and the key is refused whole."""
        raw = {"repo": "r", "github_repo": "acme/r", "month_ceiling_usd": 9, "vms": [], "spend_guard": True}
        self.assertIn("spend_guard", rule.config(raw)[1])
        for f in ("lib/burst.py", "lib/burst_live.py", "lib/burst_nodes.py", "bin/burst"):
            with open(os.path.join(LIB, "..", f), encoding="utf-8") as src:
                self.assertNotIn("burst_guard", src.read(), f)


if __name__ == "__main__":
    unittest.main(verbosity=2)
