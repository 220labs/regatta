"""Whether a meeting holds this Mac now, for `navigate recordings transcribe` (S3, R6).

Four signs, any one enough: navigator running, a timed event with a conference link or a guest in progress or due
within ten minutes, and the microphone in use, which is the only sign of a meeting navigator does not hear that ran
past its end. A sign that cannot be read holds too. Answers are closed words: no title or name leaves (R17).
Stdlib only, Python 3.9 compatible.
"""
import ctypes
import datetime
import http.client
import os
import sys
from typing import Any, Callable, Dict, Iterable, Optional, Set, Tuple

DUE_S = 600
QUERY_MARGIN_S = 60          # events_due reads this far beyond the ten-minute hold
HOLDS = {
    "navigator": "navigator is running a meeting",
    "microphone": "the microphone is in use",
    "microphone_unread": "whether the microphone is in use cannot be read",
    "meeting": "a meeting on the calendar is in progress",
    "due": "a meeting starts within ten minutes",
    "calendar_unread": "the calendar cannot be read",
}
_SYSTEM_OBJECT = 1


class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


def _code(four: str) -> int:
    return int.from_bytes(four.encode("ascii"), "big")


def _core_audio() -> Tuple[Any, Any]:
    ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    size_fn, data_fn = ca.AudioObjectGetPropertyDataSize, ca.AudioObjectGetPropertyData
    head = [ctypes.c_uint32, ctypes.POINTER(_Address), ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    size_fn.argtypes, size_fn.restype = head, ctypes.c_int32
    data_fn.argtypes, data_fn.restype = head + [ctypes.c_void_p], ctypes.c_int32
    return size_fn, data_fn


def _mic_running(size_fn: Any, data_fn: Any) -> bool:
    """True when any device with an input stream runs in some process (a headset that is one device with its speaker
    counts while it plays: a wait, never a transcription beside a call)."""
    def size_of(obj: int, selector: str, scope: str) -> Optional[int]:
        n = ctypes.c_uint32(0)
        rc = size_fn(obj, ctypes.byref(_Address(_code(selector), _code(scope), 0)), 0, None, ctypes.byref(n))
        if rc & 0xFFFFFFFF in (_code("!obj"), _code("!dev")) and obj != _SYSTEM_OBJECT:
            return None                                                 # unplugged since the list was read
        if rc:
            raise OSError(f"CoreAudio answered {rc}")
        return n.value

    def read(obj: int, selector: str, count: int) -> Optional[Any]:
        buf = (ctypes.c_uint32 * max(count, 1))()
        n = ctypes.c_uint32(ctypes.sizeof(buf))
        rc = data_fn(obj, ctypes.byref(_Address(_code(selector), _code("glob"), 0)), 0, None, ctypes.byref(n), buf)
        if rc & 0xFFFFFFFF in (_code("!obj"), _code("!dev")) and obj != _SYSTEM_OBJECT:
            return None
        if rc:
            raise OSError(f"CoreAudio answered {rc}")
        return buf[:n.value // 4]

    for dev in read(_SYSTEM_OBJECT, "dev#", (size_of(_SYSTEM_OBJECT, "dev#", "glob") or 0) // 4) or ():
        if size_of(dev, "stm#", "inpt"):
            state = read(dev, "gone", 1)
            if state and state[0]:
                return True
    return False


def mic_in_use() -> bool:
    """Whether any program on this Mac hears a microphone; raises OSError when macOS does not say.

    `NAVIGATE_MIC_IN_USE` (0 or 1) stands in for tests. Off macOS there is no navigator and no microphone to ask.
    """
    stand_in = os.environ.get("NAVIGATE_MIC_IN_USE")
    if stand_in in ("0", "1"):
        return stand_in == "1"
    if sys.platform != "darwin":
        return False
    try:
        return _mic_running(*_core_audio())
    except AttributeError as e:
        raise OSError(f"CoreAudio does not load: {e}") from None


def event_hold(ev: Any, mine: Set[str], now: datetime.datetime, rec: Any) -> Optional[str]:
    """`meeting`, `due` or None for one calendar event; REC is the loaded recordingslib."""
    if not isinstance(ev, dict) or ev.get("status") == "cancelled" or ev.get("eventType") in rec.NOT_INVITES:
        return None
    bounds = [ev.get("start"), ev.get("end")]
    if all(isinstance(t, dict) and isinstance(t.get("date"), str) and t.get("dateTime") is None for t in bounds):
        dates = [datetime.date.fromisoformat(t["date"]) for t in bounds]
        if dates[1] <= dates[0] or any(d.isoformat() != t["date"] for d, t in zip(dates, bounds)):
            raise ValueError("invalid all-day bounds")
        return None
    if not all(isinstance(t, dict) and isinstance(t.get("dateTime"), str) and t.get("date") is None for t in bounds):
        raise ValueError("unreadable timed bounds")
    times = [t["dateTime"] for t in bounds]
    start, end = (rec.parse_rfc3339(t) for t in times)
    if end < start:             # equal ones are a reminder of no minutes
        raise ValueError("invalid timed bounds")
    manual = ((ev.get("extendedProperties") or {}).get("private") or {}).get("navigator_manual") == "1"
    if end <= now or start > now + datetime.timedelta(seconds=DUE_S) or rec.declined(ev) or \
            (not manual and rec.solo_block(ev, mine)):
        return None
    return "meeting" if start <= now else "due"


def hold(
    navigator: Callable[[], bool],
    events: Callable[[datetime.datetime], Dict[str, Iterable[Dict[str, Any]]]],
    rec: Any,
    mic: Callable[[], bool] = mic_in_use,
    clock: Optional[Callable[[], datetime.datetime]] = None,
) -> Optional[str]:
    """The first of HOLDS that keeps whisper off this Mac now, or None. EVENTS maps each source calendar to what it
    holds from NOW to DUE_S + QUERY_MARGIN_S on, and raises where it cannot say. A slow read is refreshed once;
    if that read too exhausts the margin, the calendar cannot clear the next window."""
    try:
        if navigator():
            return "navigator"
    except Exception:  # cq: broad-except whatever its state files hold, a sign that cannot be read holds
        return "navigator"
    try:
        if mic():
            return "microphone"
    except OSError:
        return "microphone_unread"
    clock = clock or (lambda: datetime.datetime.now(datetime.timezone.utc))
    queried = clock()
    try:
        for _ in range(2):
            by_cal = events(queried)
            now = clock()
            mine = {c.lower() for c in by_cal}
            found = {event_hold(ev, mine, now, rec) for evs in by_cal.values() for ev in evs}
            if "meeting" in found or "due" in found:
                return "meeting" if "meeting" in found else "due"
            if 0 <= (now - queried).total_seconds() < QUERY_MARGIN_S:
                return None
            queried = now
    except (RuntimeError, OSError, ValueError, OverflowError, TypeError, KeyError, AttributeError,
            http.client.HTTPException):
        # navigate's CalendarError is a RuntimeError. Any read that fails holds; its text may name an account.
        return "calendar_unread"
    return "calendar_unread"
