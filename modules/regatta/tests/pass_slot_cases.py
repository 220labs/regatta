#!/usr/bin/env python3
"""The core's pass_slot: one rule that names a weekly pass's cycle, whatever clock its host keeps (evolve-any-node S1).
  python3 modules/regatta/tests/pass_slot_cases.py"""
import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.TemporaryDirectory()
os.environ["REGATTA_CONFIG"] = TMP.name      # before the core is loaded: it binds its config dir once
os.environ.pop("WEEKLY_CYCLE", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import common  # noqa: E402
import pass_slot  # noqa: E402

LA = "sat\n07:00\nAmerica/Los_Angeles\n"     # as the overlay writes a value: a word a line


def utc(*a):
    return dt.datetime(*a, tzinfo=dt.timezone.utc)


class Slot(unittest.TestCase):
    def setUp(self):
        self.assertEqual(str(common.CONFIG), TMP.name)
        self.key = Path(TMP.name) / pass_slot.KEY
        self.key.parent.mkdir(exist_ok=True)
        self.addCleanup(lambda: self.key.unlink() if self.key.exists() else None)

    def write(self, text):
        self.key.write_text(text, encoding="utf-8")

    def test_reads_a_word_a_line_or_one_line(self):
        for text in (LA, "Saturday 07:00 America/Los_Angeles  # the owner's word\n"):
            self.write(text)
            self.assertEqual((pass_slot.pass_slot()[:3], str(pass_slot.pass_slot()[3])), ((5, 7, 0), "America/Los_Angeles"))

    def test_no_key_is_no_slot(self):
        self.assertIsNone(pass_slot.pass_slot())
        with self.assertRaisesRegex(pass_slot.SlotError, "is not set"):
            pass_slot.cycle_at(utc(2026, 3, 4))

    def test_refuses_what_does_not_read(self):
        for text, why in (("sat 07:00", "2 word"), ("", "0 word"), ("sat 07:00 PST extra", "4 word"), ("sad 07:00 UTC", "weekday"),
                          ("sat 7:00 UTC", "no time"), ("sat 24:00 UTC", "no time"), ("sat 07:00 localtime", "IANA"),
                          ("sat 07:00 ../../etc/passwd", "IANA"), ("sat 07:00 +08:00", "IANA"), ("sat 07:00 Mars/Base", "does not load")):
            self.write(text)
            with self.assertRaisesRegex(pass_slot.SlotError, why, msg=text):
                pass_slot.pass_slot()

    def test_two_hosts_on_two_clocks_name_one_cycle(self):
        self.write(LA)
        for hour, want in ((6, "2026-W10"), (7, "2026-W11")):   # Monday 9 March, 06:30 and 07:30 UTC: DST began on the 8th
            at = utc(2026, 3, 9, hour, 30)
            for off in (-10, 0, 14):
                self.assertEqual(pass_slot.cycle_at(at.astimezone(dt.timezone(dt.timedelta(hours=off)))), want)

    def test_instants_and_the_newest_closed_cycle(self):
        self.write("sat 07:00 UTC")
        self.assertEqual(pass_slot.instants("2026-W10"),
                         {"due": utc(2026, 3, 7, 7), "close": utc(2026, 3, 8, 21), "deadline": utc(2026, 3, 9, 2)})
        for now, want in ((utc(2026, 3, 8, 23), "2026-W09"), (utc(2026, 3, 9, 1, 59), "2026-W09"), (utc(2026, 3, 9, 2), "2026-W10"),
                          (utc(2026, 3, 15, 23), "2026-W10"), (utc(2027, 1, 4, 3), "2026-W53")):
            self.assertEqual(pass_slot.cycle_closed(now), want, now)

    def test_a_cycles_days_are_its_week_and_one_either_side(self):
        days = pass_slot.cycle_days("2026-W10")
        self.assertEqual((days[0], days[-1], len(days)), ("2026-03-01", "2026-03-09", 9))
        for bad in ("2026-W54", "2026-W00", "2026-10", None, "2026-W10\n"):
            with self.assertRaises(pass_slot.SlotError, msg=repr(bad)):
                pass_slot.cycle_days(bad)

    def test_a_name_handed_down_wins_then_the_slot_then_the_old_rule(self):
        noon = utc(2026, 3, 9, 6, 30)   # Monday here, still Sunday in the slot's zone

        def name(day, given=None):
            return pass_slot.name_cycle(day, given, lambda d: "old", now=noon)
        cycle, note = name("2026-03-09")
        self.assertEqual(cycle, "old")
        self.assertIn("aurora/pass-slot is not set", note)
        self.write(LA)
        self.assertEqual(name("2026-03-09"), ("2026-W10", None))
        self.assertEqual(name("2026-03-10"), ("2026-W11", None))   # no day of this host's now: its own week
        with mock.patch.dict(os.environ, WEEKLY_CYCLE="2026-W07"):
            self.assertEqual((name("2026-03-09")[0], name("2026-03-09", "2026-W05")[0]), ("2026-W07", "2026-W05"))
            self.assertEqual(pass_slot.day_cycle("2026-03-09", now=noon)[0], "2026-W10")
        with self.assertRaises(pass_slot.SlotError):
            name("2026-03-09", "last week")

    def test_what_a_receipt_counts_for(self):
        for cycle, day, want in (("2026-W10", "2026-03-04", "2026-W10"), ("2026-W10", "2026-03-09", "2026-W10"),
                                 ("2026-W11", "2026-03-08", "2026-W10"), (None, "2026-03-04", "2026-W10"),
                                 (7, "2026-03-04", "2026-W10"), ("2026-W53", "2027-01-03", "2026-W53")):
            self.assertEqual(pass_slot.counts_for(cycle, day), want, (cycle, day))

    def test_a_host_west_of_the_slots_zone_keeps_its_name(self):
        ran = "2026-03-08T16:30:00-07:00"   # Sunday there, Monday in Berlin
        self.assertEqual(pass_slot.counts_for("2026-W11", "2026-03-08", ran), "2026-W10")   # no slot: the old Sunday rule
        self.write("sat 07:00 Europe/Berlin")
        self.assertEqual(pass_slot.counts_for("2026-W11", "2026-03-08", ran), "2026-W11")
        for old in ("2026-03-08T10:00:00-07:00", "2026-03-08T16:30:00", "yesterday", 7, None):
            self.assertEqual(pass_slot.counts_for("2026-W11", "2026-03-08", old), "2026-W10", old)


if __name__ == "__main__":
    unittest.main()
