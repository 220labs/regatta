"""pass_slot — the one rule that names a weekly pass's cycle (evolve-any-node S1). Stdlib, 3.9.

A cycle is the ISO week (`2026-W52`) of the slot's date in the slot's zone. The slot is one config key,
`aurora/pass-slot`: a weekday, a time and an IANA zone, a word a line or all on one (`sat 07:00
America/Los_Angeles`). Every host reads the same three words, so two hosts on two wall clocks name one cycle.
A slot with no zone is refused (SlotError): no host's own clock stands in for it. With no key at all pass_slot()
is None, and each caller keeps the rule it had, saying so (name_cycle's note).

A cycle's instants, all in the slot's zone: `due` (the slot), `close` (that week's Sunday 21:00, past which no
pass is claimed) and `deadline` (the Monday after, 02:00, past which the week is judged). aurora's `evolve`,
`scope-pass` and `weekly-run` name their passes here."""
import datetime as dt
import os
import re
import struct

import common

KEY = "aurora/pass-slot"
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
CYCLE = re.compile(r"(2\d{3})-W(\d{2})", re.A)
# a named place or UTC: `localtime` and `posixrules`, which some zone folders hold, are the host's own clock
ZONE = re.compile(r"UTC|[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9][A-Za-z0-9_+-]*)+", re.A)
ZONE_ERRORS = (ImportError, LookupError, OSError, RuntimeError, ValueError, struct.error, AssertionError)


class SlotError(ValueError):
    """The slot, or a cycle handed in, does not read: the caller starts and records nothing on a guess."""


def pass_slot():
    """(weekday 0-6, hour, minute, zone) from the key, None where there is no key; SlotError on any other text."""
    lines, why = common.config_read(KEY)
    if why:
        raise SlotError("%s cannot be read (%s)" % (KEY, why))
    if lines is None:
        return None
    words = " ".join(lines).split(" #", 1)[0].split()
    if len(words) != 3:
        raise SlotError("%s holds %d word(s), not a weekday, a time and a zone (`sat 07:00 America/Los_Angeles`)"
                        % (KEY, len(words)))
    day, at, name = words
    names = DAYS if day.lower() in DAYS else NAMES
    clock = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", at, re.A)
    if day.lower() not in names:
        raise SlotError("%s: %r is no weekday" % (KEY, day))
    if not clock:
        raise SlotError("%s: %r is no time (HH:MM)" % (KEY, at))
    if not ZONE.fullmatch(name):
        raise SlotError("%s: %r is no IANA zone (a place, `Europe/Berlin`, or UTC)" % (KEY, name))
    try:
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(name)
    except ZONE_ERRORS as e:
        raise SlotError("%s: the zone %s does not load here (%s)" % (KEY, name, type(e).__name__)) from None
    return names.index(day.lower()), int(clock.group(1)), int(clock.group(2)), zone


def week_of(day):
    """DAY's own ISO week: a date, or its YYYY-MM-DD."""
    return (dt.date.fromisoformat(day) if isinstance(day, str) else day).strftime("%G-W%V")


def monday(cycle):
    """The Monday CYCLE opens on; SlotError where it is no ISO week."""
    m = CYCLE.fullmatch(cycle) if isinstance(cycle, str) else None
    try:
        return dt.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
    except (AttributeError, ValueError):
        raise SlotError("%r is no ISO week (YYYY-Www)" % (cycle,)) from None


def cycle_days(cycle):
    """The days whose records may be CYCLE's: its week and a day either side, for a host whose date runs ahead or
    behind the slot's zone and for a pass that crossed the week's end."""
    mon = monday(cycle)
    return [(mon + dt.timedelta(days=i)).isoformat() for i in range(-1, 8)]


def cycle_at(when, slot=None):
    """The cycle the instant WHEN (an aware datetime) falls in, by SLOT (default: the key's, which must be there)."""
    return week_of(when.astimezone(_need(slot)[3]).date())


def instants(cycle, slot=None):
    """{due, close, deadline}: CYCLE's three instants, aware, in the slot's zone."""
    weekday, hour, minute, zone = _need(slot)
    mon = monday(cycle)

    def at(days, h, m=0):
        return dt.datetime.combine(mon + dt.timedelta(days=days), dt.time(h, m), tzinfo=zone)
    return {"due": at(weekday, hour, minute), "close": at(6, 21), "deadline": at(7, 2)}


def cycle_closed(now, slot=None):
    """The newest cycle whose deadline has passed at NOW: the one a barrier judges."""
    slot = _need(slot)
    mon = monday(cycle_at(now, slot)) - dt.timedelta(days=7)   # this week's deadline is always ahead
    if instants(week_of(mon), slot)["deadline"] > now:         # Monday, before 02:00: last week is open still
        mon -= dt.timedelta(days=7)
    return week_of(mon)


def _need(slot):
    slot = slot or pass_slot()
    if not slot:
        raise SlotError("%s is not set" % KEY)
    return slot


def day_cycle(day, keyless=week_of, now=None):
    """(cycle, note) of a pass dated DAY (a host's date) by the rule alone: the cycle of now where DAY is this
    host's today, else DAY's own week. With no key: KEYLESS(DAY), and a note that says so."""
    slot = pass_slot()
    if not slot:
        cycle = keyless(day)
        return cycle, "%s is not set: %s is named %s by this host's date, the rule before the slot" % (KEY, day, cycle)
    now = now or dt.datetime.now().astimezone()
    return (cycle_at(now, slot) if day == now.date().isoformat() else week_of(day)), None


def name_cycle(day, given=None, keyless=week_of, now=None):
    """(cycle, note) for a pass dated DAY: GIVEN (a caller's --cycle), else WEEKLY_CYCLE (the cycle weekly-run
    started the pass for, which a pass that crosses the week's end keeps), else day_cycle."""
    handed = given or os.environ.get("WEEKLY_CYCLE")
    if handed:
        monday(handed)
        return handed, None
    return day_cycle(day, keyless, now)


def counts_for(cycle, day, time=None):
    """The cycle a receipt dated DAY that names CYCLE counts for: that one, but its day's own week where it names none,
    or one whose Monday comes after its day (evolve named a Sunday's pass by the next week before the slot). A host west
    of the slot's zone writes such a pair too: the receipt's TIME, in the slot's zone, tells it apart."""
    try:
        if dt.date.fromisoformat(day) >= monday(cycle):
            return cycle
        at = dt.datetime.fromisoformat(time or "")
        if at.tzinfo and cycle_at(at) == cycle:
            return cycle
    except (SlotError, TypeError, ValueError, OverflowError):   # no cycle, no slot, no time: the old rule's reading
        pass
    return week_of(day)
