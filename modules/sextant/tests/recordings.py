#!/usr/bin/env python3
"""Portable cases for `lib/recordingslib.py`, `lib/reccutlib.py` and `navigate recordings plan|whose|add` (S1, S2).

Uses scratch directories and a loopback stub Google Calendar/OAuth server (any OS, no network).
"""
import contextlib
import datetime
import errno
import io
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import unittest.mock
import urllib.parse
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SEXTANT = Path(__file__).resolve().parents[1]
# public-deps: optional — navigate is held off the public copy until its publish review
NAVIGATE = SEXTANT / "bin" / "navigate"

sys.path.insert(0, str(SEXTANT / "lib"))
import find_core  # noqa: E402
import reccutlib  # noqa: E402
import recordingslib  # noqa: E402

AT = "@"


def _addr(user, domain):
    return user + AT + domain


CAL_A = _addr("cal-a", "own.example")
CAL_B = _addr("cal-b", "own.example")
FRIEND = _addr("friend", "ownlist.example")
BOB_PERS = _addr("bob.personal", "mail.example")
ACME_A = _addr("a", "acme.example")
ACME_X = _addr("x", "acme.example")
ACME_HOST = _addr("host", "acme.example")
BETA_B = _addr("b", "beta.example")
BETA_Y = _addr("y", "beta.example")
STRANGER_U = _addr("stranger", "unknown.example")
STRANGER_O = _addr("stranger", "other.example")
CANARY_EMAIL = _addr("canary.person", "acme.example")
CAL_SOURCES = (CAL_A, CAL_B)
NOW = datetime.datetime.now(datetime.timezone.utc).replace(minute=0, second=0, microsecond=0)


def _iso(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ev(eid, uid, summary, cal, end_ago_h=2, dur_h=1, attendees=None, organizer=None, **kw):
    end = NOW - datetime.timedelta(hours=end_ago_h)
    start = end - datetime.timedelta(hours=dur_h)
    if attendees is None:
        attendees = [{"email": cal, "self": True, "responseStatus": "accepted"},
                     {"email": FRIEND, "responseStatus": "accepted"}]
    if organizer is None:
        organizer = {"email": cal, "self": True}
    ev = {
        "id": eid,
        "iCalUID": uid,
        "summary": summary,
        "status": "confirmed",
        "start": {"dateTime": _iso(start)},
        "end": {"dateTime": _iso(end)},
        "organizer": organizer,
        "attendees": attendees,
        "hangoutLink": "https://video.example/room-" + eid,
    }
    ev.update(kw)
    return ev


class _StubGoogle:
    """In-process loopback HTTP server for OAuth token refresh and Calendar events.list."""

    def __init__(self, calendars):
        self.calendars = calendars
        self.requests = []
        self._lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def _send(self, code, payload):
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _record(self, method, path, query, body=""):
                with outer._lock:
                    outer.requests.append({"method": method, "path": path, "query": query, "body": body})

            def do_POST(self):
                u = urllib.parse.urlsplit(self.path)
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n).decode("utf-8") if n else ""
                form = {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}
                self._record("POST", u.path, {}, raw)
                if u.path == "/token" and form.get("grant_type") == "refresh_token":
                    if form.get("client_id") == "cid" and form.get("client_secret") == "csec" and form.get("refresh_token") == "rt1":
                        return self._send(200, {"access_token": "at1", "expires_in": 3599, "token_type": "Bearer"})
                    return self._send(400, {"error": "invalid_grant"})
                return self._send(403, {"error": {"message": "read-only stub"}})

            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                q = urllib.parse.parse_qs(u.query)
                self._record("GET", urllib.parse.unquote(u.path), q)
                if self.headers.get("Authorization") != "Bearer at1":
                    return self._send(401, {"error": {"message": "unauthenticated"}})
                parts = [urllib.parse.unquote(p) for p in u.path.split("/")[2:]]
                if len(parts) == 3 and parts[0] == "calendars" and parts[2] == "events":
                    cal = parts[1]
                    if cal not in outer.calendars:
                        return self._send(404, {"error": {"message": "Not Found"}})
                    items = list(outer.calendars[cal])
                    if q.get("showDeleted", ["false"])[0] == "false":
                        items = [ev for ev in items if ev.get("status") != "cancelled"]
                    off = int(q.get("pageToken", ["0"])[0])
                    page_size = 3
                    out = {"items": items[off:off + page_size], "timeZone": "UTC"}
                    if off + page_size < len(items):
                        out["nextPageToken"] = str(off + page_size)
                    return self._send(200, out)
                return self._send(404, {"error": {"message": "Not Found"}})

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


_SUITE_TD = None
_SUITE_SAVED_ENV = None
_SUITE_SAVED_COMMON_CFG = None
_SUITE_COMMON = None


def setUpModule():
    global _SUITE_TD, _SUITE_SAVED_ENV, _SUITE_SAVED_COMMON_CFG, _SUITE_COMMON
    _SUITE_TD = tempfile.TemporaryDirectory()
    suite_root = Path(_SUITE_TD.name)
    _SUITE_SAVED_ENV = {k: os.environ.get(k) for k in ("REGATTA_CONFIG", "HOME")}
    scratch_cfg = suite_root / "suite-cfg"
    scratch_cfg.mkdir(parents=True, exist_ok=True)
    os.environ["REGATTA_CONFIG"] = str(scratch_cfg)
    os.environ["HOME"] = str(suite_root / "suite-u")
    find_core.require()
    import common as core_common
    _SUITE_SAVED_COMMON_CFG = core_common.CONFIG
    core_common.CONFIG = scratch_cfg
    _SUITE_COMMON = core_common


def tearDownModule():
    global _SUITE_TD, _SUITE_SAVED_ENV, _SUITE_SAVED_COMMON_CFG, _SUITE_COMMON
    if _SUITE_COMMON is not None:
        _SUITE_COMMON.CONFIG = _SUITE_SAVED_COMMON_CFG
    if _SUITE_SAVED_ENV is not None:
        for k, v in _SUITE_SAVED_ENV.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    if _SUITE_TD is not None:
        _SUITE_TD.cleanup()
    _SUITE_TD = None
    _SUITE_SAVED_ENV = None
    _SUITE_SAVED_COMMON_CFG = None
    _SUITE_COMMON = None


class RecordingsUnitTests(unittest.TestCase):
    """Portable direct tests of `lib/recordingslib.py` (runs with or without bin/navigate)."""

    @classmethod
    def setUpClass(cls):
        cls.common = _SUITE_COMMON

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        self.cfg = self.root / "cfg"
        self.state = self.root / "state"
        self.log = self.root / "logs" / "recordings.log"
        self.own_file = self.cfg / "sextant" / "recordings-own"
        self.repos_file = self.cfg / "wharf" / "repos.json"
        self.own_file.parent.mkdir(parents=True, exist_ok=True)
        self.repos_file.parent.mkdir(parents=True, exist_ok=True)
        self.own_file.write_text("# owner's own contacts\n" + FRIEND + "\n", encoding="utf-8")
        self.repos_file.write_text(json.dumps({
            "repos": {"r-acme": {}, "r-beta": {}, "r-open": {}},
            "scopes": {
                "acme": {"confidential": True, "repos": ["r-acme"]},
                "beta": {"confidential": True, "repos": ["r-beta"]},
                "open-proj": {"confidential": False, "repos": ["r-open"]},
            },
        }), encoding="utf-8")
        self.orgs = [
            {"name": "acme", "domains": ["acme.example"], "people": [BOB_PERS], "scope": "acme"},
            {"name": "beta", "domains": ["beta.example"], "people": [], "scope": "beta"},
        ]

    def tearDown(self):
        self.td.cleanup()

    def _row(self, rid):
        return json.loads((self.state / "meetings" / (rid + ".json")).read_text(encoding="utf-8"))

    def _plan(self, cal_events, orgs=None, org_errors=(), repos_path=None, own_path=None, common_mod="DEFAULT"):
        cm = self.common if common_mod == "DEFAULT" else common_mod
        return recordingslib.plan(
            cal_events,
            CAL_SOURCES,
            self.orgs if orgs is None else orgs,
            org_errors,
            common_mod=cm,
            now=NOW,
            days=3,
            state_dir=self.state,
            log_path=self.log,
            own_list_path=self.own_file if own_path is None else own_path,
            repos_path=self.repos_file if repos_path is None else repos_path,
        )

    def test_core_cases_survey_and_privacy(self):
        canary_title = "Quartz Lantern Briefing 8174"
        canary_email = CANARY_EMAIL
        rec_att = {"fileId": "drv-rec-1", "mimeType": "video/mp4", "title": canary_title + " video"}
        notes_att = {"fileId": "drv-notes-1", "mimeType": "application/vnd.google-apps.document", "title": canary_title + " notes"}
        no_id_att = {"mimeType": "video/mp4", "title": "no file id"}
        ev_rec = _ev("e1", "uid-rec@cal", "Own recorded", CAL_A, end_ago_h=2, attachments=[rec_att, notes_att, no_id_att])
        ev_unrec = _ev("e2", "uid-unrec@cal", "Own unrecorded", CAL_A, end_ago_h=3)
        ev_org = _ev("e3", "uid-org@cal", canary_title, CAL_A, end_ago_h=4,
                     description=f"<p>{canary_title} secret words</p>",
                     attendees=[{"email": CAL_A, "self": True}, {"email": canary_email, "displayName": "Canary Person"}],
                     attachments=[{"fileId": "drv-org-rec", "mimeType": "video/mp4", "title": canary_title}])
        ev_two = _ev("e4", "uid-two@cal", "Joint call", CAL_A, end_ago_h=5,
                     attendees=[{"email": CAL_A, "self": True}, {"email": ACME_A}, {"email": BETA_B}])
        ev_net = _ev("e5", "uid-net@cal", "Expert call", CAL_A, end_ago_h=6,
                     description="<p>network: Quarry Experts</p>",
                     attachments=[{"fileId": "drv-net-1", "mimeType": "video/mp4"}])
        ev_pers = _ev("e6", "uid-pers@cal", "Org guest personal", CAL_B, end_ago_h=7,
                      attendees=[{"email": CAL_B, "self": True}, {"email": f"Bob <{BOB_PERS}>"}])
        ev_unplaced = _ev("e7", "uid-unp@cal", "Stranger call", CAL_B, end_ago_h=8,
                          attendees=[{"email": CAL_B, "self": True}, {"email": STRANGER_U}])
        ev_hidden1 = _ev("e8", "uid-hid1@cal", "Hidden flag", CAL_B, end_ago_h=9, guestsCanSeeOtherGuests=False)
        ev_hidden2 = _ev("e9", "uid-hid2@cal", "Hidden list", CAL_B, end_ago_h=10,
                         organizer={"email": ACME_HOST},
                         attendees=[{"email": CAL_B, "self": True}])
        ev_short = _ev("e10", "uid-short@cal", "Shortened", CAL_B, end_ago_h=11, attendeesOmitted=True)
        # Non-ended, all-day, solo block, and fromGmail should all be skipped
        ev_future = _ev("ef", "uid-fut@cal", "Still running", CAL_A, end_ago_h=-1)
        ev_allday = {"id": "ea", "iCalUID": "uid-ad@cal", "summary": "Offsite", "status": "confirmed",
                     "start": {"date": "2026-12-28"}, "end": {"date": "2026-12-29"},
                     "attendees": [{"email": CAL_A, "self": True}, {"email": FRIEND}]}
        ev_solo = _ev("es", "uid-solo@cal", "Focus", CAL_A, end_ago_h=2,
                      attendees=[{"email": CAL_A, "self": True}], hangoutLink="")
        ev_gmail = _ev("eg", "uid-gm@cal", "Flight", CAL_A, end_ago_h=2, eventType="fromGmail")

        old_umask = os.umask(0o002)
        try:
            res = self._plan({
                CAL_A: [ev_rec, ev_unrec, ev_org, ev_two, ev_net, ev_future, ev_allday, ev_solo, ev_gmail],
                CAL_B: [ev_pers, ev_unplaced, ev_hidden1, ev_hidden2, ev_short],
            })
        finally:
            os.umask(old_umask)

        by_id = {r["id"]: r for r in res["meetings"]}
        self.assertEqual(len(by_id), 9)
        self.assertEqual(res["counts"], {"own": 2, "org": 2, "ask": 5, "network": 1})
        self.assertEqual(res["missing_scope_profiles"], [])
        self.assertFalse(res["torn_registry"])

        id_rec = recordingslib.opaque_id(recordingslib.invite_key(ev_rec))
        id_unrec = recordingslib.opaque_id(recordingslib.invite_key(ev_unrec))
        id_org = recordingslib.opaque_id(recordingslib.invite_key(ev_org))
        id_two = recordingslib.opaque_id(recordingslib.invite_key(ev_two))
        id_net = recordingslib.opaque_id(recordingslib.invite_key(ev_net))
        id_pers = recordingslib.opaque_id(recordingslib.invite_key(ev_pers))
        id_unp = recordingslib.opaque_id(recordingslib.invite_key(ev_unplaced))
        id_hid1 = recordingslib.opaque_id(recordingslib.invite_key(ev_hidden1))
        id_hid2 = recordingslib.opaque_id(recordingslib.invite_key(ev_hidden2))
        id_short = recordingslib.opaque_id(recordingslib.invite_key(ev_short))

        self.assertEqual(by_id[id_rec]["owner"], "own")
        self.assertTrue(by_id[id_rec]["recorded"])
        # file ids stand in the owner's own row alone, and in no printed row
        self.assertEqual([r["id"] for r in res["meetings"] if "attachments" in r], [])
        self.assertEqual(self._row(id_org)["attachments"], [])
        self.assertEqual(self._row(id_org)["counts"]["recordings"], 1)
        self.assertEqual(self._row(id_rec)["attachments"], [
            {"file_id": "drv-notes-1", "kind": "notes"},
            {"file_id": "drv-rec-1", "kind": "recording"},
        ])
        self.assertEqual(by_id[id_unrec]["owner"], "own")
        self.assertFalse(by_id[id_unrec]["recorded"])
        self.assertEqual(by_id[id_org]["owner"], "acme")
        self.assertEqual(by_id[id_pers]["owner"], "acme")
        self.assertEqual(by_id[id_two]["owner"], "ask")
        self.assertIn("two_orgs", by_id[id_two]["ask_reasons"])
        self.assertEqual(by_id[id_unp]["owner"], "ask")
        self.assertIn("unplaced_guest", by_id[id_unp]["ask_reasons"])
        self.assertEqual(by_id[id_hid1]["owner"], "ask")
        self.assertIn("hidden_guests", by_id[id_hid1]["ask_reasons"])
        self.assertEqual(by_id[id_hid2]["owner"], "ask")
        self.assertIn("hidden_guests", by_id[id_hid2]["ask_reasons"])
        self.assertEqual(by_id[id_short]["owner"], "ask")
        self.assertIn("shortened_guests", by_id[id_short]["ask_reasons"])
        # network: call is only counted — never gets a state row
        self.assertNotIn(id_net, by_id)
        self.assertFalse((self.state / "meetings" / (id_net + ".json")).exists())

        # Per-calendar survey counts
        self.assertEqual(res["survey"]["calendars"][CAL_A],
                         {"meetings": 4, "conference": 4, "recorded": 2, "recordings": 2, "notes": 1, "network": 1})
        self.assertEqual(res["survey"]["calendars"][CAL_B],
                         {"meetings": 5, "conference": 5, "recorded": 0, "recordings": 0, "notes": 0, "network": 0})
        self.assertEqual(res["survey"]["total"],
                         {"meetings": 9, "conference": 9, "recorded": 2, "recordings": 2, "notes": 1, "network": 1})

        # File modes under umask 002 (state root, meetings dir, state rows, log)
        self.assertEqual(stat.S_IMODE(os.stat(self.state).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(self.state / "meetings").st_mode), 0o700)
        for p in (self.state / "meetings").glob("*.json"):
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600, p)
        self.assertEqual(stat.S_IMODE(os.stat(self.log).st_mode), 0o600)

        # Planted title and guest email absent from formatted output, JSON, logs, and every state file
        blobs = [recordingslib.format_plan(res), json.dumps(res), self.log.read_text(encoding="utf-8")]
        for p in (self.state / "meetings").glob("*.json"):
            blobs.append(p.read_text(encoding="utf-8"))
        for blob in blobs:
            self.assertNotIn(canary_title, blob)
            self.assertNotIn("Quartz Lantern", blob)
            self.assertNotIn(canary_email, blob)
            self.assertNotIn("Canary Person", blob)

    def test_recurring_two_calendars_and_same_time(self):
        # Recurring series: two ended instances share iCalUID with distinct originalStartTime
        t1 = NOW - datetime.timedelta(hours=26)
        t2 = NOW - datetime.timedelta(hours=2)
        ev_r1 = _ev("r1", "uid-series@cal", "Standup", CAL_A, end_ago_h=25, originalStartTime={"dateTime": _iso(t1)})
        ev_r2 = _ev("r2", "uid-series@cal", "Standup", CAL_A, end_ago_h=1, originalStartTime={"dateTime": _iso(t2)})
        # One invite on two calendars: accepted on both, recording attachment only on CAL_B
        ev_dup_a = _ev("da", "uid-dup@cal", "Sync", CAL_A, end_ago_h=4)
        ev_dup_b = _ev("db", "uid-dup@cal", "Sync", CAL_B, end_ago_h=4,
                       attachments=[{"fileId": "drv-dup-1", "mimeType": "video/mp4"}])
        # Accepted on CAL_B, declined on CAL_A -> kept
        ev_dec_a = _ev("xa", "uid-dec@cal", "Review", CAL_A, end_ago_h=5,
                       attendees=[{"email": CAL_A, "self": True, "responseStatus": "declined"},
                                  {"email": FRIEND}])
        ev_acc_b = _ev("xb", "uid-dec@cal", "Review", CAL_B, end_ago_h=5)
        # Two distinct calls at the exact same time
        ev_sim1 = _ev("s1", "uid-sim1@cal", "Call 1", CAL_A, end_ago_h=6, dur_h=1)
        ev_sim2 = _ev("s2", "uid-sim2@cal", "Call 2", CAL_B, end_ago_h=6, dur_h=1)

        res = self._plan({CAL_A: [ev_r1, ev_r2, ev_dup_a, ev_dec_a, ev_sim1],
                          CAL_B: [ev_dup_b, ev_acc_b, ev_sim2]})
        ids = {r["id"] for r in res["meetings"]}
        id_r1 = recordingslib.opaque_id(recordingslib.invite_key(ev_r1))
        id_r2 = recordingslib.opaque_id(recordingslib.invite_key(ev_r2))
        id_dup = recordingslib.opaque_id(recordingslib.invite_key(ev_dup_a))
        id_acc = recordingslib.opaque_id(recordingslib.invite_key(ev_acc_b))
        id_s1 = recordingslib.opaque_id(recordingslib.invite_key(ev_sim1))
        id_s2 = recordingslib.opaque_id(recordingslib.invite_key(ev_sim2))

        self.assertNotEqual(id_r1, id_r2)
        self.assertNotEqual(id_s1, id_s2)
        self.assertEqual(ids, {id_r1, id_r2, id_dup, id_acc, id_s1, id_s2})
        by_id = {r["id"]: r for r in res["meetings"]}
        self.assertTrue(by_id[id_dup]["recorded"])
        self.assertEqual(res["survey"]["calendars"][CAL_A]["recordings"], 0)
        self.assertEqual(res["survey"]["calendars"][CAL_B]["recordings"], 1)
        self.assertEqual(res["survey"]["total"]["meetings"], 6)
        self.assertEqual(res["survey"]["total"]["recordings"], 1)

    def test_replanned_exclusions_keep_progress_and_refuse_whose(self):
        for reason in ("network", "cancelled", "declined", "gone", "ineligible"):
            with self.subTest(reason=reason):
                ev = _ev(reason, "skip-" + reason, "Quartz Lantern", CAL_A,
                         attachments=[{"fileId": "drv-before", "mimeType": "video/mp4"}])
                rid = recordingslib.opaque_id(recordingslib.invite_key(ev))
                self._plan({CAL_A: [ev]})
                recordingslib.answer_whose(rid, "own", self.orgs, (), state_dir=self.state, now=NOW)
                row_path = self.state / "meetings" / (rid + ".json")
                row = self._row(rid)
                row["actions"] = {"action-key": {"card": "already-shown"}}
                recordingslib.write_json_0600(row_path, row)
                changed = dict(ev)
                if reason == "network":
                    changed["description"] = "network: Quarry Experts"
                elif reason == "cancelled":
                    changed["status"] = "cancelled"
                elif reason == "declined":
                    changed["attendees"] = [{"self": True, "responseStatus": "declined"}]
                elif reason == "ineligible":
                    changed["eventType"] = "focusTime"
                result = self._plan({CAL_A: [] if reason == "gone" else [changed]})
                saved = self._row(rid)
                self.assertEqual((saved["owner"], saved["owner_by"], saved["skip_reason"]),
                                 ("skipped", "rule", reason))
                self.assertEqual(saved["actions"], row["actions"])
                self.assertEqual(saved["first_seen"], row["first_seen"])
                self.assertEqual(saved["attachments"], [])
                self.assertEqual(saved["ask_reasons"], [])
                self.assertNotIn("answered", saved)
                self.assertEqual(stat.S_IMODE(row_path.stat().st_mode), 0o600)
                self.assertEqual(result["meetings"], [])
                self.assertEqual(result["counts"]["own"], 0)
                self.assertEqual(result["counts"]["network"], int(reason == "network"))
                before = {p: p.read_bytes() for p in (row_path, self.state / "whose.json", self.log)}
                for owner in ("own", "acme"):
                    with self.assertRaisesRegex(ValueError, "is skipped"):
                        recordingslib.answer_whose(rid, owner, self.orgs, (), state_dir=self.state, log_path=self.log)
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertNotIn("Quartz Lantern", json.dumps(result) + self.log.read_text())
                # A meeting that comes back keeps its answer, attachments and existing action keys.
                back = self._plan({CAL_A: [ev]})["meetings"][0]
                self.assertEqual((back["owner"], back["owner_by"]), ("own", "whose"))
                restored = self._row(rid)
                self.assertNotIn("skip_reason", restored)
                self.assertEqual(restored["actions"], row["actions"])
                self.assertEqual(restored["attachments"], row["attachments"])

    def test_skip_sweep_is_limited_to_saved_events_in_window(self):
        evs = [_ev(k, k, "Call", CAL_A) for k in ("old", "future", "file", "kept", "lower", "upper")]
        self._plan({CAL_A: evs})
        untouched = {}
        for ev in evs:
            rid = recordingslib.opaque_id(recordingslib.invite_key(ev))
            path = self.state / "meetings" / (rid + ".json")
            row = self._row(rid)
            key = ev["id"]
            if key in ("old", "lower"):
                row["end"] = _iso(NOW - datetime.timedelta(days=3, seconds=int(key == "old")))
            elif key in ("future", "upper"):
                row["end"] = _iso(NOW + datetime.timedelta(seconds=int(key == "future")))
            elif key == "file":
                row["kind"] = "file"
            recordingslib.write_json_0600(path, row)
            if key in ("old", "future", "file"):
                untouched[path] = path.read_bytes()
        # A declined copy cannot retire the still-accepted copy on the other calendar.
        kept = evs[3]
        declined = dict(kept, attendees=[{"self": True, "responseStatus": "declined"}])
        self._plan({CAL_A: [declined], CAL_B: [kept]})
        self.assertEqual({p: p.read_bytes() for p in untouched}, untouched)
        self.assertEqual(self._row(recordingslib.opaque_id(("kept", "")))["owner"], "own")
        for key in ("lower", "upper"):
            self.assertEqual(self._row(recordingslib.opaque_id((key, "")))["owner"], "skipped")
        # A damaged row is reported by opaque id, retained, and never copied into an error.
        path = self.state / "meetings" / (recordingslib.opaque_id(("lower", "")) + ".json")
        row = self._row(path.stem)
        row["end"] = {"canary": "Quartz Lantern"}
        recordingslib.write_json_0600(path, row)
        before = path.read_bytes()
        result = self._plan({CAL_A: [kept]})
        self.assertEqual(path.read_bytes(), before)
        self.assertIn(path.stem, result["errors"][0])
        self.assertNotIn("Quartz Lantern", json.dumps(result))

    def test_missing_scope_profile_and_torn_registry_and_whose(self):
        # Add confidential scope `vaultx` with no profile
        self.repos_file.write_text(json.dumps({
            "repos": {"r-acme": {}, "r-beta": {}, "r-vx": {}},
            "scopes": {
                "acme": {"confidential": True, "repos": ["r-acme"]},
                "beta": {"confidential": True, "repos": ["r-beta"]},
                "vaultx": {"confidential": True, "repos": ["r-vx"]},
            },
        }), encoding="utf-8")
        ev = _ev("e1", "uid-1@cal", "Own call", CAL_A, end_ago_h=2)
        res = self._plan({CAL_A: [ev], CAL_B: []})
        self.assertEqual(res["missing_scope_profiles"], ["vaultx"])
        self.assertIn("missing confidential scope profiles: vaultx", recordingslib.format_plan(res))
        row = res["meetings"][0]
        self.assertEqual(row["owner"], "ask")
        self.assertIn("missing_scope_profile", row["ask_reasons"])

        # Answering `whose` persists across re-runs and sets mode 0600 even under umask 002
        old_umask = os.umask(0o002)
        try:
            updated = recordingslib.answer_whose(row["id"], "own", self.orgs, (), state_dir=self.state, log_path=self.log)
        finally:
            os.umask(old_umask)
        self.assertEqual((updated["owner"], updated["owner_by"], updated["ask_reasons"]), ("own", "whose", []))
        self.assertEqual(stat.S_IMODE(os.stat(self.state / "whose.json").st_mode), 0o600)

        # Extra keys written by later steps survive a re-plan
        row_path = self.state / "meetings" / (row["id"] + ".json")
        saved = json.loads(row_path.read_text(encoding="utf-8"))
        saved["later_step_key"] = "kept"
        recordingslib.write_json_0600(row_path, saved)

        res2 = self._plan({CAL_A: [ev], CAL_B: []})
        self.assertEqual((res2["meetings"][0]["owner"], res2["meetings"][0]["owner_by"]), ("own", "whose"))
        self.assertNotIn("later_step_key", res2["meetings"][0])
        self.assertEqual(self._row(row["id"])["later_step_key"], "kept")

        # Torn registry makes every unplaced meeting ask
        self.repos_file.write_text("{broken json", encoding="utf-8")
        ev2 = _ev("e2", "uid-2@cal", "Second call", CAL_A, end_ago_h=3)
        res3 = self._plan({CAL_A: [ev2], CAL_B: []})
        self.assertTrue(res3["torn_registry"])
        self.assertEqual(res3["meetings"][0]["owner"], "ask")
        self.assertIn("torn_registry", res3["meetings"][0]["ask_reasons"])

        # Refusals on `whose`
        with self.assertRaises(ValueError):
            recordingslib.answer_whose("../evil", "own", self.orgs, (), state_dir=self.state)
        with self.assertRaises(ValueError):
            recordingslib.answer_whose("rec-0000000000000000", "own", self.orgs, (), state_dir=self.state)
        with self.assertRaises(ValueError):
            recordingslib.answer_whose(row["id"], "no-such-org", self.orgs, (), state_dir=self.state)

    def test_unreadable_own_list_bad_profile_and_conference_data(self):
        # conferenceData without hangoutLink still counts as a conference link
        ev_cd = _ev("ecd", "uid-cd@cal", "ConferenceData call", CAL_A, end_ago_h=2,
                    hangoutLink="",
                    conferenceData={"entryPoints": [{"entryPointType": "video", "uri": "https://call.example/123"}]})
        res = self._plan({CAL_A: [ev_cd], CAL_B: []})
        self.assertTrue(res["meetings"][0]["conference"])
        self.assertEqual(res["survey"]["total"]["conference"], 1)

        # Malformed own list fails closed
        bad_own = self.root / "bad-own"
        bad_own.write_text("not-an-email\n", encoding="utf-8")
        res_bad_own = self._plan({CAL_A: [ev_cd], CAL_B: []}, own_path=bad_own)
        self.assertEqual(res_bad_own["meetings"][0]["owner"], "ask")
        self.assertIn("unreadable_own_list", res_bad_own["meetings"][0]["ask_reasons"])

        # Unparsed profile fails closed
        res_bad_org = self._plan({CAL_A: [ev_cd], CAL_B: []}, org_errors=[{"name": "broken", "error": "broken: bad"}])
        self.assertEqual(res_bad_org["meetings"][0]["owner"], "ask")
        self.assertIn("bad_profile", res_bad_org["meetings"][0]["ask_reasons"])

        # Missing core (common_mod=None) fails closed as torn registry
        res_no_core = self._plan({CAL_A: [ev_cd], CAL_B: []}, common_mod=None)
        self.assertTrue(res_no_core["torn_registry"])
        self.assertEqual(res_no_core["meetings"][0]["owner"], "ask")
        self.assertIn("torn_registry", res_no_core["meetings"][0]["ask_reasons"])

        # Org + own-list guest -> org; org + unplaced guest -> ask
        ev_org_own = _ev("eoo", "uid-oo@cal", "Org plus friend", CAL_A, end_ago_h=3,
                         attendees=[{"email": CAL_A, "self": True},
                                    {"email": ACME_A},
                                    {"email": FRIEND}])
        ev_org_str = _ev("eos", "uid-os@cal", "Org plus stranger", CAL_A, end_ago_h=4,
                         attendees=[{"email": CAL_A, "self": True},
                                    {"email": ACME_A},
                                    {"email": STRANGER_O}])
        # In-person meeting (no conference link): counted in meetings, not conference
        ev_noconf = _ev("enc", "uid-nc@cal", "Coffee chat", CAL_A, end_ago_h=5, hangoutLink="")
        res_mix = self._plan({CAL_A: [ev_org_own, ev_org_str, ev_noconf], CAL_B: []})
        by_id = {r["id"]: r for r in res_mix["meetings"]}
        self.assertEqual(by_id[recordingslib.opaque_id(("uid-oo@cal", ""))]["owner"], "acme")
        self.assertEqual(by_id[recordingslib.opaque_id(("uid-os@cal", ""))]["owner"], "ask")
        self.assertIn("unplaced_guest", by_id[recordingslib.opaque_id(("uid-os@cal", ""))]["ask_reasons"])
        self.assertFalse(by_id[recordingslib.opaque_id(("uid-nc@cal", ""))]["conference"])
        self.assertEqual(res_mix["survey"]["total"]["meetings"], 3)
        self.assertEqual(res_mix["survey"]["total"]["conference"], 2)

        # Absent own list fails closed for own-only guests without erroring on org calls
        res_no_own = self._plan({CAL_A: [ev_noconf], CAL_B: []}, own_path=self.root / "missing-own")
        self.assertEqual(res_no_own["errors"], [])
        self.assertEqual(res_no_own["meetings"][0]["owner"], "ask")
        self.assertIn("unplaced_guest", res_no_own["meetings"][0]["ask_reasons"])

        # Profile matching by name alone without `scope:` does not cover confidential scope
        orgs_no_scope = [dict(o, scope=None) if o["name"] == "beta" else o for o in self.orgs]
        res_ns = self._plan({CAL_A: [ev_org_own], CAL_B: []}, orgs=orgs_no_scope)
        self.assertEqual(res_ns["missing_scope_profiles"], ["beta"])
        self.assertEqual(res_ns["meetings"][0]["owner"], "ask")
        self.assertIn("missing_scope_profile", res_ns["meetings"][0]["ask_reasons"])

    def test_unidentifiable_guests_additional_guests_rfc3339_log_and_revert(self):
        # (a) additionalGuests on an own-list guest, and on self alone -> ask (shortened_guests)
        ev_ag = _ev("eag", "uid-ag@cal", "Plus two", CAL_A, end_ago_h=2,
                    attendees=[{"email": CAL_A, "self": True},
                               {"email": FRIEND, "additionalGuests": 2}])
        ev_ag_self = _ev("eags", "uid-ags@cal", "Self plus one", CAL_A, end_ago_h=2, hangoutLink="",
                         attendees=[{"email": CAL_A, "self": True, "additionalGuests": 1}])
        # (b) email-less non-self non-resource attendee -> ask (unplaced_guest)
        ev_no_em = _ev("ene", "uid-ne@cal", "Email-less guest", CAL_A, end_ago_h=3,
                       attendees=[{"email": CAL_A, "self": True},
                                  {"email": FRIEND},
                                  {"displayName": "Unplaced Guest"}])
        # (c) email-less non-self organizer -> ask (unplaced_guest)
        ev_no_org = _ev("eno", "uid-no@cal", "Email-less org", CAL_A, end_ago_h=4,
                        organizer={"displayName": "External Org Host"},
                        attendees=[{"email": CAL_A, "self": True}, {"email": FRIEND}])
        # Room resource without email must not trigger unplaced_guest
        ev_room = _ev("erm", "uid-rm@cal", "With room", CAL_A, end_ago_h=5,
                      attendees=[{"email": CAL_A, "self": True},
                                 {"email": FRIEND},
                                 {"resource": True, "displayName": "Room 101"}])
        res = self._plan({CAL_A: [ev_ag, ev_ag_self, ev_no_em, ev_no_org, ev_room], CAL_B: []})
        by_id = {r["id"]: r for r in res["meetings"]}
        self.assertEqual(by_id[recordingslib.opaque_id(("uid-ag@cal", ""))]["owner"], "ask")
        self.assertIn("shortened_guests", by_id[recordingslib.opaque_id(("uid-ag@cal", ""))]["ask_reasons"])
        self.assertEqual(by_id[recordingslib.opaque_id(("uid-ags@cal", ""))]["owner"], "ask")
        self.assertIn("shortened_guests", by_id[recordingslib.opaque_id(("uid-ags@cal", ""))]["ask_reasons"])
        self.assertEqual(by_id[recordingslib.opaque_id(("uid-ne@cal", ""))]["owner"], "ask")
        self.assertIn("unplaced_guest", by_id[recordingslib.opaque_id(("uid-ne@cal", ""))]["ask_reasons"])
        self.assertEqual(by_id[recordingslib.opaque_id(("uid-no@cal", ""))]["owner"], "ask")
        self.assertIn("unplaced_guest", by_id[recordingslib.opaque_id(("uid-no@cal", ""))]["ask_reasons"])
        self.assertEqual(by_id[recordingslib.opaque_id(("uid-rm@cal", ""))]["owner"], "own")

        # parse_rfc3339 handles 1/2/4/5/7 fractional digits and lowercase z/t (Python 3.9+ safe)
        for sample, want_us in (
            ("2026-12-28T10:00:00.5Z", 500000),
            ("2026-12-28T10:00:00.12z", 120000),
            ("2026-12-28t10:00:00.1234z", 123400),
            ("2026-12-28T10:00:00.12345+02:00", 123450),
            ("2026-12-28T10:00:00.1234567Z", 123456),
            ("2026-12-28T10:00:00z", 0),
        ):
            dt = recordingslib.parse_rfc3339(sample)
            self.assertEqual(dt.microsecond, want_us, sample)

        # Reverting a whose-answered meeting to ask clears stale `answered` from its state row
        rid = recordingslib.opaque_id(("uid-ag@cal", ""))
        recordingslib.answer_whose(rid, "acme", self.orgs, (), state_dir=self.state, log_path=self.log)
        row_before = json.loads((self.state / "meetings" / (rid + ".json")).read_text(encoding="utf-8"))
        self.assertIn("answered", row_before)
        res_rev = self._plan({CAL_A: [ev_ag], CAL_B: []}, org_errors=[{"name": "acme", "error": "broken"}])
        self.assertEqual((res_rev["meetings"][0]["owner"], res_rev["meetings"][0]["owner_by"]), ("ask", "rule"))
        self.assertNotIn("answered", res_rev["meetings"][0])
        row_after = json.loads((self.state / "meetings" / (rid + ".json")).read_text(encoding="utf-8"))
        self.assertNotIn("answered", row_after)

        # append_log_0600 writes into an existing parent directory without mutating its mode
        shared_dir = self.root / "shared-log-parent"
        shared_dir.mkdir(mode=0o755)
        os.chmod(shared_dir, 0o755)
        shared_log = shared_dir / "rec.log"
        recordingslib.append_log_0600(shared_log, "plan\ttest=1")
        self.assertTrue(shared_log.is_file())
        self.assertEqual(stat.S_IMODE(os.stat(shared_log).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(shared_dir).st_mode), 0o755)

    def test_what_is_left_out_and_what_must_ask(self):
        def ended(uid, cal=CAL_A, **kw):
            return _ev(uid, uid, "Call", cal, **kw)

        me_declined = [{"email": CAL_A, "self": True, "responseStatus": "declined"}, {"email": FRIEND}]
        host = ended("host", organizer={"email": STRANGER_O})
        res = self._plan({CAL_A: [
            host,
            ended("declined", attendees=me_declined),
            ended("cancelled", status="cancelled"),
            ended("old", end_ago_h=24 * 3 + 1),
            # the mark stands only on the copy the owner declined
            ended("split", attendees=me_declined, description="network: Quarry Experts"),
        ], CAL_B: [ended("split", CAL_B)]})
        self.assertEqual([r["id"] for r in res["meetings"]], [recordingslib.opaque_id(("host", ""))])
        self.assertEqual((res["meetings"][0]["owner"], res["meetings"][0]["ask_reasons"]), ("ask", ["unplaced_guest"]))
        self.assertEqual(res["counts"]["network"], 1)

        # an unreadable whose.json makes every meeting ask, and refuses a new answer
        ok = ended("ok")
        rid = recordingslib.opaque_id(("ok", ""))
        self.assertEqual(self._plan({CAL_A: [ok]})["counts"]["own"], 1)
        (self.state / "whose.json").write_text("{torn", encoding="utf-8")
        self.assertIn("unreadable_whose", self._plan({CAL_A: [ok]})["meetings"][0]["ask_reasons"])
        with self.assertRaises(ValueError):
            recordingslib.answer_whose(rid, "own", self.orgs, (), state_dir=self.state)
        (self.state / "whose.json").unlink()

        # a row that does not read is set aside whole and said, never written over
        (self.state / "meetings" / (rid + ".json")).write_text('{"later": ', encoding="utf-8")
        res = self._plan({CAL_A: [ok]})
        aside = list((self.state / "meetings").glob(rid + ".json.unread-*"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in aside], ['{"later": '])
        self.assertIn("set aside as " + aside[0].name, res["errors"][0])
        self.assertEqual(self._row(rid)["owner"], "own")

    def test_absent_registry_is_none_only_where_none_was_meant(self):
        gone = self.root / "gone.json"
        with unittest.mock.patch.dict(os.environ):
            os.environ.pop("CLAUDE_REPOS_JSON", None)
            self.assertEqual(recordingslib.read_scope_registry(self.common), ([], False))
            self.assertEqual(recordingslib.read_scope_registry(self.common, gone), ([], True))
            with unittest.mock.patch.object(self.common, "overlay_installed", return_value=True):
                self.assertEqual(recordingslib.read_scope_registry(self.common), ([], True))
            os.environ["CLAUDE_REPOS_JSON"] = str(gone)
            self.assertEqual(recordingslib.read_scope_registry(self.common), ([], True))

    def _crossed(self, first, second):
        """Run FIRST, and start SECOND the moment FIRST has read whose.json."""
        read, started = recordingslib.read_whose, []

        def reading(state_dir):
            got = read(state_dir)
            if not started:
                started.append(threading.Thread(target=second))
                started[0].start()
                started[0].join(0.5)        # time enough to finish where nothing holds it back
            return got

        with unittest.mock.patch.object(recordingslib, "read_whose", reading):
            first()
            started[0].join(20)
            self.assertFalse(started[0].is_alive())

    def test_an_answer_given_during_another_run_stands(self):
        evs = [_ev(u, u, "Call", CAL_A, attendees=[{"email": CAL_A, "self": True}, {"email": STRANGER_U}]) for u in ("x", "y")]
        x, y = (recordingslib.opaque_id((u, "")) for u in ("x", "y"))
        self._plan({CAL_A: evs})

        def answer(rid):
            recordingslib.answer_whose(rid, "acme", self.orgs, (), state_dir=self.state)

        self._crossed(lambda: self._plan({CAL_A: evs}), lambda: answer(x))
        self.assertEqual(self._row(x)["owner"], "acme")
        (self.state / "whose.json").unlink()
        self._crossed(lambda: answer(x), lambda: answer(y))
        self.assertEqual(set(json.loads((self.state / "whose.json").read_text(encoding="utf-8"))), {x, y})

    def test_a_guest_only_a_refused_copy_names_still_counts(self):
        video = [{"fileId": "drv-1", "mimeType": "video/mp4"}]
        kept = _ev("b", "uid-two@cal", "Call", CAL_B, attachments=video)
        me = {"email": CAL_A, "self": True}
        acme = [me, {"email": ACME_A}]

        def other(**kw):
            return _ev("a", "uid-two@cal", "Call", CAL_A, **kw)

        declined = dict(me, responseStatus="declined")
        for name, copy, owner, reason in (
            ("declined", other(attendees=[declined, {"email": ACME_A}]), "acme", None),
            ("cancelled", other(attendees=acme, status="cancelled"), "acme", None),
            ("moved", other(attendees=acme, end_ago_h=-5), "acme", None),
            ("accepted", other(attendees=acme), "acme", None),
            ("hides guests", other(attendees=[declined], guestsCanSeeOtherGuests=False), "ask", "hidden_guests"),
            ("cuts the list", other(attendees=[declined], attendeesOmitted=True), "ask", "shortened_guests"),
            ("a guest with no address", other(attendees=[declined, {"displayName": "X"}]), "ask", "unplaced_guest"),
            ("bare", {"id": "a", "iCalUID": "uid-two@cal", "status": "cancelled"}, "own", None),
        ):
            with self.subTest(name):
                row = self._plan({CAL_A: [copy], CAL_B: [kept]})["meetings"][0]
                self.assertEqual(row["owner"], owner)
                self.assertEqual(row["ask_reasons"], [reason] if reason else [])
                self.assertEqual(self._row(row["id"])["attachments"],
                                 [{"file_id": "drv-1", "kind": "recording"}] if owner == "own" else [])

        # a guest only the refused copy shows does not make the accepted copy's empty list a shown one
        shown = other(attendees=[declined, {"email": FRIEND}])
        row = self._plan({CAL_A: [shown], CAL_B: [dict(kept, attendees=[{"email": CAL_B, "self": True}])]})["meetings"][0]
        self.assertEqual((row["owner"], row["ask_reasons"]), ("ask", ["hidden_guests"]))

    def test_a_damaged_answers_file_or_row_is_said(self):
        ev = _ev("e1", "uid-1@cal", "Call", CAL_A)
        rid = self._plan({CAL_A: [ev]})["meetings"][0]["id"]
        whose = self.state / "whose.json"

        def asks():
            row = self._plan({CAL_A: [ev]})["meetings"][0]
            self.assertEqual((row["owner"], row["ask_reasons"]), ("ask", ["unreadable_whose"]))

        for body in ("[]", json.dumps({rid: "own"})):
            whose.write_text(body, encoding="utf-8")
            asks()
        whose.unlink()
        whose.symlink_to(self.root / "not-there")
        asks()
        whose.unlink()
        whose.write_text("{}", encoding="utf-8")
        real = json.loads

        def deep(mark):
            def loads(text, *args, **kw):
                if mark(text):
                    raise RecursionError("nested too deep")
                return real(text, *args, **kw)
            return unittest.mock.patch.object(recordingslib.json, "loads", loads)

        with deep(lambda text: text == "{}"):
            asks()
        with deep(lambda text: rid in text), self.assertRaisesRegex(ValueError, "cannot read state row"):
            recordingslib.answer_whose(rid, "own", self.orgs, (), state_dir=self.state)

    def test_a_stuck_run_is_said_not_waited_for(self):
        ev = _ev("e1", "uid-1@cal", "Call", CAL_A)
        rid = self._plan({CAL_A: [ev]})["meetings"][0]["id"]
        with recordingslib._locked(self.state), unittest.mock.patch.object(recordingslib, "LOCK_WAIT_S", 0.1):
            with self.assertRaises(recordingslib.StateBusy):
                self._plan({CAL_A: [ev]})
            with self._memory_cli() as nav:
                for args in ({"recordings": "plan", "days": 3, "json": True},
                             {"recordings": "whose", "id": rid, "owner": "own"}):
                    with unittest.mock.patch.object(nav, "_unattended_by", lambda *a: None), \
                            contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                        nav.cmd_recordings(types.SimpleNamespace(**args))
                    self.assertIn("another recordings run has held the state", err.getvalue())

    def test_a_late_own_answer_says_which_plan_reads_its_files(self):
        ev = _ev("e1", "uid-1@cal", "Call", CAL_A, end_ago_h=71, attendees=[{"email": CAL_A, "self": True}, {"email": STRANGER_U}],
                 attachments=[{"fileId": "drv-1", "mimeType": "video/mp4"}])
        rid = self._plan({CAL_A: [ev]})["meetings"][0]["id"]
        self.assertEqual(self._row(rid)["owner"], "ask")
        later = NOW + datetime.timedelta(days=2)
        row = recordingslib.answer_whose(rid, "own", self.orgs, (), state_dir=self.state)
        self.assertIsNone(recordingslib.days_to_reach(row, NOW - datetime.timedelta(hours=24)))
        self.assertEqual(recordingslib.days_to_reach(row, NOW), 4)      # the default plan reaches it for one hour more
        self.assertEqual(recordingslib.days_to_reach(row, NOW + datetime.timedelta(days=363)), 366)
        self.assertEqual(recordingslib.days_to_reach(row, NOW + datetime.timedelta(days=400)), 0)
        need = recordingslib.days_to_reach(row, later)
        self.assertEqual(need, 6)
        for days, files in ((3, []), (need, [{"file_id": "drv-1", "kind": "recording"}])):
            recordingslib.plan({CAL_A: [ev]}, CAL_SOURCES, self.orgs, (), common_mod=self.common, now=later, days=days,
                               state_dir=self.state, own_list_path=self.own_file, repos_path=self.repos_file)
            self.assertEqual(self._row(rid)["attachments"], files)
        self.assertIsNone(recordingslib.days_to_reach(self._row(rid), later))
        moved = recordingslib.answer_whose(rid, "acme", self.orgs, (), state_dir=self.state)
        self.assertEqual((moved["owner"], moved["attachments"], self._row(rid)["attachments"]), ("acme", [], []))
        for ago, words in ((10, "navigate recordings plan --days 12"), (400, "no plan reaches its files")):
            old = dict(self._row(rid), end=_iso(NOW - datetime.timedelta(days=ago)))
            recordingslib.write_json_0600(self.state / "meetings" / (rid + ".json"), old)
            with self._memory_cli() as nav, unittest.mock.patch.object(nav, "_unattended_by", lambda *a: None), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                nav.cmd_recordings(types.SimpleNamespace(recordings="whose", id=rid, owner="own"))
            self.assertIn(words, err.getvalue())

    def test_an_answer_is_for_the_meeting_it_was_given_for(self):
        def call(guest, ago):
            return _ev("e1", "uid-1@cal", "Call", CAL_A, end_ago_h=ago, attendees=[{"email": CAL_A, "self": True}, {"email": guest}],
                       attachments=[{"fileId": "drv-1", "mimeType": "video/mp4"}])

        def placed(ev, orgs=None):
            row = self._plan({CAL_A: [ev]}, orgs=orgs)["meetings"][0]
            return row["owner"], row["owner_by"], row["ask_reasons"]

        rid = self._plan({CAL_A: [call(STRANGER_U, 40)]})["meetings"][0]["id"]
        recordingslib.answer_whose(rid, "own", self.orgs, (), state_dir=self.state)
        self.assertEqual(placed(call(STRANGER_U, 40)), ("own", "whose", []))
        self.assertEqual(placed(call(ACME_A, 5)), ("acme", "rule", []))         # moved, and its guest is another one
        self.assertEqual(self._row(rid)["attachments"], [])
        self.assertEqual(placed(call(STRANGER_U, 5)), ("ask", "rule", ["unplaced_guest"]))
        recordingslib.answer_whose(rid, "acme", self.orgs, (), state_dir=self.state)
        renamed = [dict(self.orgs[0], name="acme-new"), self.orgs[1]]
        self.assertEqual(placed(call(STRANGER_U, 5), renamed), ("ask", "rule", ["answer_names_no_profile"]))

    def test_a_network_mark_is_read_wherever_it_stands(self):
        mark = "network: Quarry Experts"
        texts = [f"Dial-in 1{a}{mark}{b}" for a, b in (
            ("<br>", ""), ("<ul><li>", "</li></ul>"), ("<div>", "</div>"), ('<p class="x">', "</p>"),
            ("<blockquote>", "</blockquote>"), ("<table><tr><td>", "</td></tr></table>"))]
        texts += [f"Dial-in 1{a}{mark}" for a in ('<br class="">', "<hr>", "<section>", "<dd>")]
        texts += ["network:<ul><li>Quarry</li></ul>", "network: <p>Quarry</p>", "<b>Network:</b><div>Quarry</div>",
                  "<table><tr><td>network:</td><td>Quarry</td></tr></table>", "Dial-in 1<ul><li>network:<ul><li>Quarry</li></ul>"]
        # the mark's own cell closing, an empty list inside its cell or the name's, and a second mark after an empty cell
        texts += ["<table><tr><td>network:</td></tr><tr><td>Quarry</td></tr></table>",
                  "<table><tr><td>network:</td><td><ul></ul>Quarry</td></tr></table>",
                  "<table><tr><td>network:<ul></ul><ol></ol></td><td>Quarry</td></tr></table>",
                  "<dl><dt>network:<ul></ul></dt><dd>Quarry</dd></dl>",
                  "<table><tr><td>network:</td><td></td><td>network:</td><td>Quarry</td></tr></table>"]
        evs = [_ev(f"e{i}", f"uid-{i}@cal", "Call", CAL_A, description=t) for i, t in enumerate(texts)]
        evs.append(_ev("title", "uid-title@cal", mark, CAL_A))
        self.assertEqual(self._plan({CAL_A: evs})["counts"], {"own": 0, "org": 0, "ask": 0, "network": len(evs)})
        for text in ("our <b>network: </b> and <preface>network: X", "network: none", "network:<ul><li>none</li></ul>",
                     "network:<br>Agenda", 'network:<br class="">Agenda', "<p>network:</p><p>Agenda</p>",
                     # an empty cell, `dd` or list ends the mark's field: what follows is the next one's text
                     "<table><tr><td>network:</td><td></td></tr><tr><td>Agenda</td></tr></table>",
                     "<table><tr><th>network:</th><th>&nbsp;</th><th>Agenda</th></tr></table>",
                     "<dl><dt>network:</dt><dd></dd><dt>Agenda</dt></dl>", "network:<ul></ul>Agenda",
                     "<table><tr><td>network:<ul></ul></td><td></td><td>Agenda</td></tr></table>",
                     "<table><tr><td>network:</td><td><ul></td><td>Agenda</td></tr></table>",
                     "network:<ol><li></ol>- Agenda"):
            with self.subTest(text):
                plain = _ev("plain", "uid-plain@cal", "Call", CAL_A, description=text)
                self.assertEqual(self._plan({CAL_A: [plain]})["counts"]["own"], 1)

    def test_the_owners_own_block_and_look_alike_domains(self):
        me = {"email": CAL_A, "self": True}
        for organizer, link, want in ((me, "", []), (me, "https://video.example/x", ["ask"]), ({"email": FRIEND}, "", ["ask"])):
            ev = _ev("solo", "uid-solo@cal", "Block", CAL_A, attendees=[], organizer=organizer, guestsCanSeeOtherGuests=False,
                     hangoutLink=link)
            self.assertEqual([r["owner"] for r in self._plan({CAL_A: [ev]})["meetings"]], want)
        for domain, owner in (("eu.acme.example", "acme"), ("notacme.example", "ask")):
            ev = _ev("d", "uid-d@cal", "Call", CAL_A, attendees=[me, {"email": _addr("x", domain)}])
            self.assertEqual(self._plan({CAL_A: [ev]})["meetings"][0]["owner"], owner)

    def test_cli_a_login_that_does_not_read_is_no_state_fault(self):
        def gone():
            raise FileNotFoundError(2, "No such file or directory", "/usr/bin/security")

        with self._memory_cli() as nav, unittest.mock.patch.object(nav, "token_load", gone), \
                contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            nav.cmd_recordings(types.SimpleNamespace(recordings="plan", days=3, json=True))
        self.assertIn("the Google login cannot be read", err.getvalue())
        self.assertNotIn("state cannot be written", err.getvalue())

    @contextlib.contextmanager
    def _memory_cli(self):
        if not NAVIGATE.is_file():
            self.skipTest("bin/navigate is not present in this copy")
        # public-deps: optional — the guard above skips copies without bin/navigate
        nav = self.common.load_source("recordings_cli_test", str(NAVIGATE))
        with unittest.mock.patch.dict(os.environ, {
            "NAVIGATE_RECORDINGS_STATE": str(self.state), "NAVIGATE_RECORDINGS_LOG": str(self.log),
            "NAVIGATE_RECORDINGS_OWN": str(self.own_file), "CLAUDE_REPOS_JSON": str(self.repos_file),
        }), unittest.mock.patch.multiple(nav, _lib=lambda *args: recordingslib,
                                         _common_mod=lambda: self.common, read_orgs=lambda: (self.orgs, []),
                                         token_load=lambda: {"ok": True}, access_token=lambda store: "at1",
                                         CAL_SOURCES=CAL_SOURCES):
            yield nav

    def _calendar_reply(self, calendars, path, query):
        cal = urllib.parse.unquote(path.split("/")[2])
        items = list(calendars.get(cal, []))
        if query["showDeleted"] == "false":
            items = [ev for ev in items if ev.get("status") != "cancelled"]
        return 200, {"items": items, "timeZone": "UTC"}

    def test_cli_network_marker_only_on_cancelled_calendar_copy(self):
        ev = _ev("accepted", "cancelled-mark", "Quartz Lantern", CAL_A,
                 attachments=[{"fileId": "drv-before", "mimeType": "video/mp4"}])
        rid = self._plan({CAL_A: [ev]})["meetings"][0]["id"]
        path = self.state / "meetings" / (rid + ".json")
        row = self._row(rid)
        row["actions"] = {"action-key": "already-shown"}
        recordingslib.write_json_0600(path, row)
        cancelled = dict(ev, id="cancelled", status="cancelled", description="network: Quarry Experts")
        calendars = {CAL_A: [ev], CAL_B: [cancelled, _ev("other", "other", "Call", CAL_B, status="cancelled")]}
        queries = []

        def gapi(method, path, token, query):
            self.assertEqual(method, "GET")
            queries.append(dict(query))
            return self._calendar_reply(calendars, path, query)

        with self._memory_cli() as nav, unittest.mock.patch.object(nav, "gapi", gapi):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                nav.cmd_recordings(types.SimpleNamespace(recordings="plan", days=3, json=True))
        result = json.loads(out.getvalue())
        self.assertEqual(result["counts"], {"own": 0, "org": 0, "ask": 0, "network": 1})
        self.assertEqual(result["meetings"], [])
        self.assertEqual([q["showDeleted"] for q in queries], ["true", "true"])
        saved = self._row(rid)
        self.assertEqual((saved["owner"], saved["skip_reason"], saved["attachments"]), ("skipped", "network", []))
        self.assertEqual(saved["actions"], row["actions"])
        self.assertEqual(len(list((self.state / "meetings").glob("*.json"))), 1)
        self.assertNotIn("Quartz Lantern", out.getvalue() + self.log.read_text())

    def test_cli_overlapping_plans_collect_and_persist_in_lock_order(self):
        ev = _ev("overlap", "overlap", "Quartz Lantern", CAL_A,
                 attachments=[{"fileId": "drv-before", "mimeType": "video/mp4"}])
        rid = self._plan({CAL_A: [ev]})["meetings"][0]["id"]
        row = self._row(rid)
        row["actions"] = {"action-key": "already-shown"}
        recordingslib.write_json_0600(self.state / "meetings" / (rid + ".json"), row)
        calendars = {CAL_A: [ev], CAL_B: []}
        a_read, release_a, b_attempt, b_read = (threading.Event() for _ in range(4))
        errors, writes = [], []
        real_lock, real_write = recordingslib._locked, recordingslib.write_json_0600

        @contextlib.contextmanager
        def locking(state_dir):
            if threading.current_thread().name == "plan-b":
                b_attempt.set()
            with real_lock(state_dir):
                yield

        def gapi(method, path, token, query):
            result = self._calendar_reply(calendars, path, query)
            if threading.current_thread().name == "plan-a" and not a_read.is_set():
                a_read.set()
                if not release_a.wait(10):
                    raise RuntimeError("older snapshot was not released")
            elif threading.current_thread().name == "plan-b":
                b_read.set()
            return result

        def writing(path, obj):
            real_write(path, obj)
            if path.name == rid + ".json":
                writes.append(obj["owner"])

        with self._memory_cli() as nav, unittest.mock.patch.object(nav, "gapi", gapi), \
                unittest.mock.patch.object(recordingslib, "_locked", locking), \
                unittest.mock.patch.object(recordingslib, "write_json_0600", writing):
            def run():
                try:
                    nav.cmd_recordings(types.SimpleNamespace(recordings="plan", days=3, json=True))
                except BaseException as exc:
                    errors.append(exc)

            a, b = (threading.Thread(target=run, name=name) for name in ("plan-a", "plan-b"))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                a.start()
                try:
                    self.assertTrue(a_read.wait(10))
                    calendars[CAL_A] = [dict(ev, description="network: Quarry Experts")]
                    b.start()
                    self.assertTrue(b_attempt.wait(10))
                    self.assertFalse(b_read.wait(0.2), "a newer read overtook the older plan's persistence")
                finally:
                    release_a.set()
                    a.join(10)
                    if b.ident is not None:
                        b.join(10)
        self.assertFalse(a.is_alive())
        self.assertFalse(b.is_alive())
        self.assertEqual(errors, [])
        self.assertTrue(b_read.is_set())
        self.assertEqual(writes, ["own", "skipped"])
        saved = self._row(rid)
        self.assertEqual((saved["owner"], saved["skip_reason"], saved["attachments"]), ("skipped", "network", []))
        self.assertEqual(saved["actions"], row["actions"])
        self.assertNotIn("Quartz Lantern", out.getvalue() + self.log.read_text())

    def test_cli_delayed_plan_reads_profiles_under_lock(self):
        ev = _ev("profile-overlap", "profile-overlap", "Quartz Lantern", CAL_A,
                 attachments=[{"fileId": "drv-before", "mimeType": "video/mp4"}])
        rid = self._plan({CAL_A: [ev]})["meetings"][0]["id"]
        row = self._row(rid)
        row["actions"] = {"action-key": "already-shown"}
        recordingslib.write_json_0600(self.state / "meetings" / (rid + ".json"), row)
        current_profiles = list(self.orgs)
        a_attempt, release_a = threading.Event(), threading.Event()
        errors, reads, writes, holders = [], [], [], set()
        real_lock, real_write = recordingslib._locked, recordingslib.write_json_0600

        @contextlib.contextmanager
        def locking(state_dir):
            name = threading.current_thread().name
            if name == "profile-a":
                a_attempt.set()
                if not release_a.wait(10):
                    raise RuntimeError("delayed profile plan was not released")
            with real_lock(state_dir):
                holders.add(name)
                try:
                    yield
                finally:
                    holders.remove(name)

        def profiles():
            name = threading.current_thread().name
            reads.append((name, name in holders))
            return json.loads(json.dumps(current_profiles)), []

        def writing(path, obj):
            real_write(path, obj)
            if path.name == rid + ".json":
                writes.append(obj["owner"])

        def gapi(method, path, token, query):
            return self._calendar_reply({CAL_A: [ev]}, path, query)

        with self._memory_cli() as nav, unittest.mock.patch.multiple(nav, read_orgs=profiles, gapi=gapi), \
                unittest.mock.patch.object(recordingslib, "_locked", locking), \
                unittest.mock.patch.object(recordingslib, "write_json_0600", writing):
            def run():
                try:
                    nav.cmd_recordings(types.SimpleNamespace(recordings="plan", days=3, json=True))
                except BaseException as exc:
                    errors.append(exc)

            a = threading.Thread(target=run, name="profile-a")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                a.start()
                try:
                    self.assertTrue(a_attempt.wait(10))
                    current_profiles[0] = dict(current_profiles[0], people=current_profiles[0]["people"] + [FRIEND])
                    run()
                    self.assertEqual(self._row(rid)["owner"], "acme")
                finally:
                    release_a.set()
                    a.join(10)
        self.assertFalse(a.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(writes, ["acme", "acme"])
        self.assertEqual([held for _, held in reads], [True, True])
        self.assertEqual(reads[-1][0], "profile-a")
        saved = self._row(rid)
        self.assertEqual((saved["owner"], saved["attachments"]), ("acme", []))
        self.assertEqual(saved["actions"], row["actions"])
        self.assertNotIn("Quartz Lantern", out.getvalue() + self.log.read_text())


class NavigateRecordingsCLITests(unittest.TestCase):
    """End-to-end tests of `navigate recordings plan|whose` and profile keys against a stub Google."""

    def setUp(self):
        if not NAVIGATE.is_file():
            self.skipTest("bin/navigate is not present in this copy")
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        self.cfg = self.root / "cfg"
        self.orgs_dir = self.root / "orgs"
        self.state = self.root / "rec-state"
        self.log = self.root / "logs" / "recordings.log"
        self.tok = self.root / "token.json"
        self.orgs_dir.mkdir(parents=True)
        (self.cfg / "sextant").mkdir(parents=True)
        (self.cfg / "wharf").mkdir(parents=True)
        (self.cfg / "sextant" / "recordings-own").write_text(FRIEND + "\n", encoding="utf-8")
        (self.cfg / "wharf" / "repos.json").write_text(json.dumps({
            "repos": {"r-acme": {}, "r-beta": {}, "r-missing": {}},
            "scopes": {
                "acme": {"confidential": True, "repos": ["r-acme"]},
                "beta": {"confidential": True, "repos": ["r-beta"]},
            },
        }), encoding="utf-8")
        (self.orgs_dir / "acme.md").write_text(
            f"---\nname: acme\ndomains: acme.example\npeople: {BOB_PERS}\nscope: acme\nlogin: work-a\n---\n",
            encoding="utf-8",
        )
        (self.orgs_dir / "beta.md").write_text(
            "---\nname: beta\ndomains: beta.example\nscope: beta\nlogin: work-b\n---\n",
            encoding="utf-8",
        )
        self.tok.write_text(json.dumps({
            "client_id": "cid", "client_secret": "csec", "refresh_token": "rt1",
            "scopes": ["https://www.googleapis.com/auth/calendar.events.readonly"],
        }), encoding="utf-8")

    def tearDown(self):
        self.td.cleanup()

    def _env(self, stub):
        env = dict(os.environ)
        for k in ("CLAUDE_REPOS_JSON", "NAVIGATE_RECORDINGS_OWN", "REGATTA_HOME",
                  "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
                  "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            env.pop(k, None)
        env.update({
            "HOME": str(self.root / "u"),
            "NO_PROXY": "127.0.0.1,localhost",
            "REGATTA_CONFIG": str(self.cfg),
            "NAVIGATE_ORGS": str(self.orgs_dir),
            "NAVIGATE_TOKEN_FILE": str(self.tok),
            "NAVIGATE_GOOGLE_API": f"http://127.0.0.1:{stub.port}/api",
            "NAVIGATE_GOOGLE_TOKEN_URL": f"http://127.0.0.1:{stub.port}/token",
            "NAVIGATE_SOURCE_CALENDARS": f"{CAL_A},{CAL_B}",
            "NAVIGATE_RECORDINGS_STATE": str(self.state),
            "NAVIGATE_RECORDINGS_LOG": str(self.log),
        })
        return env

    def _run(self, stub, *args, **env):
        # public-deps: optional — setUp skips this class unless bin/navigate is present
        return subprocess.run(
            [sys.executable, str(NAVIGATE), *args],
            env=dict(self._env(stub), **env),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_end_to_end_plan_whose_and_orgs_people(self):
        canary = "Secret Obsidian Merger 5592"
        t1 = NOW - datetime.timedelta(hours=25)
        t2 = NOW - datetime.timedelta(hours=3)
        cals = {
            CAL_A: [
                _ev("e1", "uid-rec@cal", "Recorded own", CAL_A, end_ago_h=2,
                    attachments=[{"fileId": "f1", "mimeType": "video/mp4"},
                                 {"fileId": "n1", "mimeType": "application/vnd.google-apps.document"}]),
                _ev("e2", "uid-org@cal", canary, CAL_A, end_ago_h=3,
                    attendees=[{"email": CAL_A, "self": True}, {"email": BOB_PERS}]),
                _ev("e3", "uid-two@cal", "Two orgs", CAL_A, end_ago_h=4,
                    attendees=[{"email": CAL_A, "self": True}, {"email": ACME_X}, {"email": BETA_Y}]),
                _ev("e4", "uid-net@cal", "Network call", CAL_A, end_ago_h=5, description="network: Quarry Experts"),
                _ev("e5", "uid-dup@cal", "On two cals", CAL_A, end_ago_h=6),
                _ev("e6", "uid-rec-s@cal", "Series", CAL_A, end_ago_h=24, originalStartTime={"dateTime": _iso(t1)}),
                _ev("e7", "uid-rec-s@cal", "Series", CAL_A, end_ago_h=2, originalStartTime={"dateTime": _iso(t2)}),
            ],
            CAL_B: [
                _ev("e5b", "uid-dup@cal", "On two cals", CAL_B, end_ago_h=6,
                    attachments=[{"fileId": "f-dup", "mimeType": "video/mp4"}]),
                _ev("e8", "uid-hid@cal", "Hidden", CAL_B, end_ago_h=7, guestsCanSeeOtherGuests=False),
                _ev("e9", "uid-sho@cal", "Shortened", CAL_B, end_ago_h=8, attendeesOmitted=True),
                _ev("e10", "uid-same@cal", "Concurrent", CAL_B, end_ago_h=2),
            ],
        }
        with _StubGoogle(cals) as stub:
            # Verify `navigate orgs --for` recognizes `people:` and `--json` exposes `scope` and `people`
            ro = self._run(stub, "orgs", "--for", BOB_PERS, "--json")
            self.assertEqual(ro.returncode, 0, ro.stderr)
            self.assertEqual(json.loads(ro.stdout)[0]["is"], "acme")
            acme = json.loads(self._run(stub, "orgs", "--json").stdout)["organizations"][0]
            self.assertEqual((acme["scope"], acme["people"]), ("acme", [BOB_PERS]))

            # Run `navigate recordings plan --json`
            r = self._run(stub, "recordings", "plan", "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            # Only GET requests went to the Calendar API (strictly read-only on Google)
            api_methods = {req["method"] for req in stub.requests if req["path"].startswith("/api/")}
            self.assertEqual(api_methods, {"GET"})
            self.assertEqual(data["counts"]["network"], 1)
            self.assertEqual(len(data["meetings"]), 9)
            by_id = {m["id"]: m for m in data["meetings"]}
            id_two = recordingslib.opaque_id(("uid-two@cal", ""))
            id_org = recordingslib.opaque_id(("uid-org@cal", ""))
            self.assertEqual(by_id[id_org]["owner"], "acme")
            self.assertEqual(by_id[id_two]["owner"], "ask")
            self.assertIn("two_orgs", by_id[id_two]["ask_reasons"])

            self.assertNotIn("file_id", r.stdout)

            # Plain text output and log never leak the planted title
            r_txt = self._run(stub, "recordings", "plan")
            self.assertEqual(r_txt.returncode, 0, r_txt.stderr)
            self.assertIn(f"survey {CAL_A}:", r_txt.stdout)
            self.assertIn(f"survey {CAL_B}:", r_txt.stdout)
            for text in (r.stdout, r.stderr, r_txt.stdout, r_txt.stderr, self.log.read_text(encoding="utf-8")):
                self.assertNotIn(canary, text)
                self.assertNotIn("Obsidian", text)

            # Answer `whose` via CLI and verify persistence on next `plan`
            rw = self._run(stub, "recordings", "whose", id_two, "acme")
            self.assertEqual(rw.returncode, 0, rw.stderr)
            self.assertEqual(rw.stdout.strip(), f"{id_two}  acme")
            r2 = self._run(stub, "recordings", "plan", "--json")
            self.assertEqual(r2.returncode, 0, r2.stderr)
            by_id2 = {m["id"]: m for m in json.loads(r2.stdout)["meetings"]}
            self.assertEqual((by_id2[id_two]["owner"], by_id2[id_two]["owner_by"]), ("acme", "whose"))

            # Torn registry via CLI fails closed to ask
            (self.cfg / "wharf" / "repos.json").write_text("not-json", encoding="utf-8")
            rt = self._run(stub, "recordings", "plan", "--json")
            self.assertEqual(rt.returncode, 0, rt.stderr)
            dt = json.loads(rt.stdout)
            self.assertTrue(dt["torn_registry"])
            id_rec = recordingslib.opaque_id(("uid-rec@cal", ""))
            by_idt = {m["id"]: m for m in dt["meetings"]}
            self.assertEqual(by_idt[id_rec]["owner"], "ask")
            self.assertIn("torn_registry", by_idt[id_rec]["ask_reasons"])

            # Malformed people:/scope: in a profile is refused by `orgs` and fails closed in `recordings plan`
            (self.orgs_dir / "bad.md").write_text("---\nname: bad\npeople: not-an-email\nlogin: work-a\n---\n", encoding="utf-8")
            r_bad_orgs = self._run(stub, "orgs")
            self.assertEqual(r_bad_orgs.returncode, 1)
            self.assertIn("not an address", r_bad_orgs.stderr)
            r_bad_plan = self._run(stub, "recordings", "plan", "--json")
            self.assertEqual(r_bad_plan.returncode, 0, r_bad_plan.stderr)
            d_bad = json.loads(r_bad_plan.stdout)
            by_idb = {m["id"]: m for m in d_bad["meetings"]}
            self.assertEqual(by_idb[id_rec]["owner"], "ask")
            self.assertIn("bad_profile", by_idb[id_rec]["ask_reasons"])

            # An address in a profile that does not parse reaches neither stream of `recordings plan`
            for people in (f" Jane Canary <{CANARY_EMAIL}>", f"\n  - {CANARY_EMAIL}"):
                (self.orgs_dir / "bad.md").write_text(f"---\nname: bad\npeople:{people}\nlogin: work-a\n---\n", encoding="utf-8")
                rq = self._run(stub, "recordings", "plan", "--json")
                self.assertEqual(rq.returncode, 0, rq.stderr)
                self.assertIn("bad cannot be read", rq.stderr)
                self.assertNotIn("canary", (rq.stdout + rq.stderr).lower())

            # Locked Keychain (token_load raising CalendarError) exits 1 cleanly with no traceback
            probe_code = (
                "import importlib.machinery, importlib.util, types, sys\n"
                "ld = importlib.machinery.SourceFileLoader('nav_k', sys.argv[1])\n"
                "mod = importlib.util.module_from_spec(importlib.util.spec_from_loader('nav_k', ld))\n"
                "ld.exec_module(mod)\n"
                "def _locked(): raise mod.CalendarError('the login Keychain refused (36): locked?')\n"
                "mod.token_load = _locked\n"
                "mod.cmd_recordings(types.SimpleNamespace(recordings='plan', days=3, json=False))\n"
            )
            # public-deps: optional — setUp skips this class unless bin/navigate is present
            r_lock = subprocess.run(
                [sys.executable, "-c", probe_code, str(NAVIGATE)],
                env=self._env(stub),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(r_lock.returncode, 1)
            self.assertIn("Keychain refused (36)", r_lock.stderr)
            self.assertNotIn("Traceback", r_lock.stderr)

    def test_cli_replans_network_and_cancelled_event(self):
        ev = _ev("e1", "replanned", "Quartz Lantern", CAL_A,
                 attachments=[{"fileId": "drv-before", "mimeType": "video/mp4"}])
        rid = recordingslib.opaque_id(recordingslib.invite_key(ev))
        calendars = {CAL_A: [ev], CAL_B: []}
        with _StubGoogle(calendars) as stub:
            for reason in ("network", "cancelled"):
                calendars[CAL_A] = [ev]
                first = self._run(stub, "recordings", "plan", "--json")
                self.assertEqual(first.returncode, 0, first.stderr)
                self.assertEqual(json.loads(first.stdout)["meetings"][0]["owner"], "own")
                changed = dict(ev, description="network: Quarry Experts") if reason == "network" else dict(ev, status="cancelled")
                calendars[CAL_A] = [changed]
                second = self._run(stub, "recordings", "plan", "--json")
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertEqual(json.loads(second.stdout)["meetings"], [])
                path = self.state / "meetings" / (rid + ".json")
                saved = json.loads(path.read_text())
                expected = "network" if reason == "network" else "cancelled"
                self.assertEqual((saved["owner"], saved["skip_reason"]), ("skipped", expected))
                refused = self._run(stub, "recordings", "whose", rid, "own")
                self.assertEqual((refused.returncode, refused.stdout), (1, ""))
                self.assertIn("is skipped", refused.stderr)
                self.assertFalse((self.state / "whose.json").exists())
                self.assertNotIn("Quartz Lantern", second.stdout + second.stderr + self.log.read_text())

    def test_refusals_are_one_line(self):
        ev = _ev("e1", "uid-1@cal", "Call", CAL_A)
        deep = _ev("e2", "uid-2@cal", "Call", CAL_A, description="<br>".join(["dial-in"] * 20 + ["network: Quarry Experts"]))
        rid = recordingslib.opaque_id(("uid-1@cal", ""))
        with _StubGoogle({CAL_A: [ev, deep], CAL_B: []}) as stub:
            r = self._run(stub, "recordings", "plan", "--json")
            self.assertEqual(json.loads(r.stdout)["counts"], {"own": 1, "org": 0, "ask": 0, "network": 1})

            def refused(code, words, *args, **env):
                got = self._run(stub, "recordings", *args, **env)
                self.assertEqual((got.returncode, got.stdout), (code, ""), got.stderr)
                self.assertIn(words, got.stderr)
                self.assertNotIn("Traceback", got.stderr)

            for name in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
                refused(1, name, "whose", rid, "own", **{name: "1"})
            for days in ("0", "9999999"):
                refused(2, "--days must be 1 to 366", "plan", "--days", days)
            a_file = self.root / "a-file"
            a_file.write_text("", encoding="utf-8")
            refused(1, "cannot be written", "plan", NAVIGATE_RECORDINGS_STATE=str(a_file))
            refused(1, "is not visible to this login", "plan", NAVIGATE_SOURCE_CALENDARS=f"{CAL_A},{BETA_B}")

            # a profile may not take a word that says whose a meeting is
            for word in ("own", "ask", "skipped"):
                bad = self.orgs_dir / (word + ".md")
                bad.write_text(f"---\nname: {word}\ndomains: {word}.example\nlogin: work-a\n---\n", encoding="utf-8")
                self.assertIn("keeps for itself", self._run(stub, "orgs").stderr)
                bad.unlink()

            # a core that is there and does not load: every meeting asks, and no answer is taken
            (self.cfg / "regatta").mkdir()
            (self.cfg / "regatta" / "overlay").write_text(str(self.root) + "\n", encoding="utf-8")
            r = self._run(stub, "recordings", "plan", "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("core does not load", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertIn("torn_registry", json.loads(r.stdout)["meetings"][0]["ask_reasons"])
            refused(1, "core does not load", "whose", rid, "own")

    def test_cli_recordings_add_end_to_end_and_refusals(self):
        canary = "Quartz Lantern Board 9912"
        ev_own = _ev("e1", "uid-add-own@cal", "Own call", CAL_A, end_ago_h=2)
        ev_org = _ev("e2", "uid-add-org@cal", "Org call", CAL_A, end_ago_h=3,
                     attendees=[{"email": CAL_A, "self": True}, {"email": ACME_A}])
        ev_ask = _ev("e3", "uid-add-ask@cal", "Ask call", CAL_A, end_ago_h=4,
                     attendees=[{"email": CAL_A, "self": True}, {"email": STRANGER_U}])
        id_own = recordingslib.opaque_id(("uid-add-own@cal", ""))
        id_org = recordingslib.opaque_id(("uid-add-org@cal", ""))
        id_ask = recordingslib.opaque_id(("uid-add-ask@cal", ""))
        ffprobe_exe, ffmpeg_exe, inv_log = _make_fake_media_tools(self.root / "tools")
        media = self.root / (canary + ".mp4")
        _write_fake_media(media, duration=5.0, subtitle="1\n00:00:01,000 --> 00:00:03,000\nRobin: I will send it.\n")
        extra = {"NAVIGATE_FFPROBE": str(ffprobe_exe), "NAVIGATE_FFMPEG": str(ffmpeg_exe)}

        with _StubGoogle({CAL_A: [ev_own, ev_org, ev_ask], CAL_B: []}) as stub:
            rp = self._run(stub, "recordings", "plan", "--json")
            self.assertEqual(rp.returncode, 0, rp.stderr)

            # Non-own meetings refused before opening file; canary absent from every output/log
            for bad_id in (id_org, id_ask, "rec-0000000000000000", "not-an-id"):
                rr = self._run(stub, "recordings", "add", bad_id, str(media), **extra)
                self.assertEqual((rr.returncode, rr.stdout), (1, ""), rr.stderr)
                self.assertNotIn("Traceback", rr.stderr)
                self.assertNotIn(canary, rr.stdout + rr.stderr + self.log.read_text(encoding="utf-8"))
            self.assertFalse(inv_log.exists())

            # An unquoted path's words are the recording's name: refused without a word of it; elsewhere argparse's own error
            for rid_ in (id_own, id_ask):
                r_split = self._run(stub, "recordings", "add", rid_, *str(media).split(" "), **extra)
                self.assertEqual((r_split.returncode, r_split.stdout), (2, ""))
                self.assertIn("quote a path that holds spaces", r_split.stderr)
                for word in canary.split(" "):
                    self.assertNotIn(word, r_split.stderr)
            r_other = self._run(stub, "recordings", "whose", id_own, "own", "extra")
            self.assertEqual(r_other.returncode, 2)
            self.assertIn("unrecognized arguments: extra", r_other.stderr)

            # Invalid CLI arguments exit 2 cleanly (including UTC-overflowing boundary --started)
            r_bad_cs = self._run(stub, "recordings", "add", id_own, str(media), "--chunk-seconds", "0", **extra)
            self.assertEqual(r_bad_cs.returncode, 2)
            r_bad_st = self._run(stub, "recordings", "add", id_own, str(media), "--started", "not-a-date", **extra)
            self.assertEqual(r_bad_st.returncode, 2)
            r_ovf_st = self._run(
                stub, "recordings", "add", id_own, str(media),
                "--started", "0001-01-01T00:00:00+05:00", **extra,
            )
            self.assertEqual(r_ovf_st.returncode, 2)
            self.assertNotIn("Traceback", r_ovf_st.stderr)

            # Corrupt/non-executable ffprobe reports CutError, never a state-write error
            bad_probe = self.root / "bad-ffprobe"
            bad_probe.write_bytes(b"\x00\x01\x02not-a-binary")
            bad_probe.chmod(0o755)
            r_exec_wait = self._run(
                stub, "recordings", "add", id_own, str(media), "--part-id", "drv-exec-err",
                NAVIGATE_FFPROBE=str(bad_probe), NAVIGATE_FFMPEG=str(ffmpeg_exe),
            )
            self.assertEqual(r_exec_wait.returncode, 0, r_exec_wait.stderr)
            rp_exec = self.state / "meetings" / (id_own + ".json")
            row_exec = json.loads(rp_exec.read_text(encoding="utf-8"))
            row_exec["pending_looks"][reccutlib.part_key_for("drv-exec-err")]["first_seen"] = recordingslib.rfc3339(
                datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=601)
            )
            rp_exec.write_text(json.dumps(row_exec), encoding="utf-8")
            r_exec_fail = self._run(
                stub, "recordings", "add", id_own, str(media), "--part-id", "drv-exec-err",
                NAVIGATE_FFPROBE=str(bad_probe), NAVIGATE_FFMPEG=str(ffmpeg_exe),
            )
            self.assertEqual(r_exec_fail.returncode, 1)
            self.assertIn("ffprobe failed to start:", r_exec_fail.stderr)
            self.assertNotIn("state cannot be written", r_exec_fail.stderr)
            self.assertNotIn("Traceback", r_exec_fail.stderr)

            # Look 1 waits (first_look); immediate Look 2 waits (settling)
            r1 = self._run(stub, "recordings", "add", id_own, str(media), "--part-id", "drv-cli-1", "--json", **extra)
            self.assertEqual(r1.returncode, 0, r1.stderr)
            d1 = json.loads(r1.stdout)
            self.assertEqual((d1["status"], d1["reason"]), ("wait", "first_look"))
            r2 = self._run(stub, "recordings", "add", id_own, str(media), "--part-id", "drv-cli-1", **extra)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertIn("wait  settling", r2.stdout)
            self.assertFalse(inv_log.exists())

            # Backdate first_seen by 601 s in scratch state so the real 10-minute check passes
            row_path = self.state / "meetings" / (id_own + ".json")
            row = json.loads(row_path.read_text(encoding="utf-8"))
            pkey = reccutlib.part_key_for("drv-cli-1")
            old_iso = recordingslib.rfc3339(
                datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=601)
            )
            row["pending_looks"][pkey]["first_seen"] = old_iso
            row_path.write_text(json.dumps(row), encoding="utf-8")

            # Look 3 cuts sound chunks and captions through an opaque link
            r3 = self._run(
                stub, "recordings", "add", id_own, str(media),
                "--part-id", "drv-cli-1", "--chunk-seconds", "3", "--json", **extra,
            )
            self.assertEqual(r3.returncode, 0, r3.stderr)
            d3 = json.loads(r3.stdout)
            self.assertEqual((d3["status"], d3["version"], d3["chunks"], d3["has_captions"]), ("cut", 1, 2, True))

            # Look 4 unchanged file returns duplicate without invoking ffmpeg again
            before_inv = len(inv_log.read_text(encoding="utf-8").splitlines())
            r4 = self._run(stub, "recordings", "add", id_own, str(media), "--part-id", "drv-cli-1", **extra)
            self.assertEqual(r4.returncode, 0, r4.stderr)
            self.assertIn("duplicate", r4.stdout)
            self.assertEqual(len(inv_log.read_text(encoding="utf-8").splitlines()), before_inv)

            # Canary name absent from every output, log, state row, and tool argv
            all_text = "\n".join([
                r1.stdout, r1.stderr, r2.stdout, r2.stderr, r3.stdout, r3.stderr, r4.stdout, r4.stderr,
                self.log.read_text(encoding="utf-8"),
                row_path.read_text(encoding="utf-8"),
                inv_log.read_text(encoding="utf-8"),
            ])
            self.assertNotIn(canary, all_text)

    def test_cli_setup_installs_ffmpeg(self):
        """`navigate setup` installs ffmpeg via brew when missing and stays idempotent once installed."""
        import importlib.machinery
        import importlib.util

        bin_dir = self.root / "fake-bin"
        bin_dir.mkdir(parents=True)
        tap_home = self.root / "tap-home"
        models_dir = self.root / "models"
        models_dir.mkdir(parents=True)
        (tap_home / "venv" / "bin").mkdir(parents=True)

        fake_yap = bin_dir / "yap"
        fake_yap.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_yap.chmod(0o755)

        brew_log = self.root / "brew.log"
        fake_brew = bin_dir / "brew"
        fake_brew.write_text(
            f"#!{sys.executable}\n"
            "import pathlib, sys\n"
            f"open({str(brew_log)!r}, 'a', encoding='utf-8').write(' '.join(sys.argv[1:]) + '\\n')\n"
            "if sys.argv[1:3] == ['install', 'ffmpeg']:\n"
            "    for n in ('ffmpeg', 'ffprobe'):\n"
            f"        p = pathlib.Path({str(bin_dir)!r}) / n\n"
            "        p.write_text('#!/bin/sh\\nexit 0\\n', encoding='utf-8')\n"
            "        p.chmod(0o755)\n",
            encoding="utf-8",
        )
        fake_brew.chmod(0o755)

        # public-deps: optional — setUp skips this class unless bin/navigate is present
        ld = importlib.machinery.SourceFileLoader("nav_setup_s2", str(NAVIGATE))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("nav_setup_s2", ld))
        ld.exec_module(mod)
        mod.TAP_HOME = tap_home
        mod.MODELS_DIR = models_dir
        catap_ver = mod.TAP_PACKAGES[0].split("==")[1]
        fake_py = tap_home / "venv" / "bin" / "python"
        fake_py.write_text(f"#!{sys.executable}\nprint({catap_ver!r})\n", encoding="utf-8")
        fake_py.chmod(0o755)
        turbo_file = models_dir / mod.WHISPER_MODELS["turbo"][0]
        turbo_file.write_bytes(b"fake-whisper-model")

        # 1. Missing ffmpeg/ffprobe -> invokes `brew install ffmpeg` and reports ffmpeg + licence
        lines = []
        with unittest.mock.patch.dict(os.environ, {"PATH": str(bin_dir)}):
            mod.setup(models=("turbo",), say=lines.append)
        self.assertEqual(brew_log.read_text(encoding="utf-8").splitlines(), ["install ffmpeg"])
        joined = "\n".join(lines)
        self.assertIn("setup: brew install ffmpeg", joined)
        self.assertIn(f"ffmpeg {bin_dir / 'ffmpeg'}", joined)
        self.assertIn("FFmpeg/FFmpeg", joined)

        # 2. Already present -> idempotent, does not invoke brew again
        lines2 = []
        with unittest.mock.patch.dict(os.environ, {"PATH": str(bin_dir)}):
            mod.setup(models=("turbo",), say=lines2.append)
        self.assertEqual(brew_log.read_text(encoding="utf-8").splitlines(), ["install ffmpeg"])
        self.assertNotIn("brew install ffmpeg", "\n".join(lines2))

        # 3. Missing ffmpeg and no brew -> clean DiarizeError naming brew install ffmpeg
        empty_bin = self.root / "no-brew-bin"
        empty_bin.mkdir()
        (empty_bin / "yap").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (empty_bin / "yap").chmod(0o755)
        with unittest.mock.patch.dict(os.environ, {"PATH": str(empty_bin)}):
            with self.assertRaises(mod.DiarizeError) as ctx:
                mod.setup(models=("turbo",), say=lambda _: None)
        self.assertIn("brew install ffmpeg", str(ctx.exception))

        # 4. TimeoutExpired from `brew install ffmpeg` becomes DiarizeError and cmd_setup dies cleanly
        timeout_bin = self.root / "timeout-bin"
        timeout_bin.mkdir()
        (timeout_bin / "yap").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (timeout_bin / "yap").chmod(0o755)
        (timeout_bin / "brew").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (timeout_bin / "brew").chmod(0o755)
        real_run = mod.subprocess.run

        def _timeout_brew(cmd, *args, **kwargs):
            if len(cmd) >= 3 and cmd[1:3] == ["install", "ffmpeg"]:
                raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout", 1800))
            return real_run(cmd, *args, **kwargs)

        with unittest.mock.patch.dict(os.environ, {"PATH": str(timeout_bin)}), \
             unittest.mock.patch.object(mod.subprocess, "run", side_effect=_timeout_brew), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err, \
             self.assertRaises(SystemExit) as sysexit:
            mod.cmd_setup(types.SimpleNamespace(whisper="turbo"))
        self.assertEqual(sysexit.exception.code, 1)
        self.assertIn("brew install ffmpeg timed out", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())

    def test_cli_recordings_add_catches_state_busy_when_both_lib_names_loaded(self):
        """`navigate_reccutlib._rec()` prefers `navigate_recordingslib` so `cmd_recordings` catches StateBusy."""
        rid = recordingslib.opaque_id(("uid-busy-add@cal", ""))
        media = self.root / "busy.mp4"
        _write_fake_media(media, duration=3.0)
        # Clear any cached navigate_* modules so _lib() loads fresh copies beside top-level recordingslib
        for key in ("navigate_recordingslib", "navigate_reccutlib"):
            sys.modules.pop(key, None)
        # public-deps: optional — setUp skips this class unless bin/navigate is present
        nav = _SUITE_COMMON.load_source("nav_busy_add_s2", str(NAVIGATE))
        nav_rec = nav._lib("recordingslib", "recordingslib.py")
        nav_cut = nav._lib("reccutlib", "reccutlib.py")
        self.assertIs(nav_cut._rec(), nav_rec)
        self.assertIsNot(nav_rec, recordingslib)
        recordingslib.write_json_0600(self.state / "meetings" / (rid + ".json"), {
            "id": rid, "kind": "event", "owner": "own", "owner_by": "rule", "ask_reasons": [],
            "attachments": [], "start": "2026-12-30T10:00:00Z", "end": "2026-12-30T11:00:00Z",
        })
        with nav_rec._locked(self.state), unittest.mock.patch.object(nav_rec, "LOCK_WAIT_S", 0.1), \
             unittest.mock.patch.dict(os.environ, {
                 "NAVIGATE_RECORDINGS_STATE": str(self.state),
                 "NAVIGATE_RECORDINGS_LOG": str(self.log),
             }), contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as sysexit:
            nav.cmd_recordings(types.SimpleNamespace(
                recordings="add", id=rid, file=str(media), part_id=None,
                started=None, chunk_seconds=300, add_replaced=False, json=False,
            ))
        self.assertEqual(sysexit.exception.code, 1)
        self.assertIn("another recordings run has held the state", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())


def _write_fake_media(path, duration=6.0, has_audio=True, subtitle=None, subtitle_codec="mov_text",
                      creation_time=None, no_index=False, extra_pad="", mutate_on_cut=None,
                      reown_on_cut=None, unlink_on_cut=None, chunk_durations=None, chunk_indices=None,
                      unlink_on_probe=None, chmod0_on_probe=None, **more):
    payload = {
        **more,
        "duration": duration,
        "has_audio": has_audio,
        "subtitle": subtitle,
        "subtitle_codec": subtitle_codec,
        "creation_time": creation_time,
        "no_index": no_index,
        "pad": extra_pad,
        "mutate_on_cut": str(mutate_on_cut) if mutate_on_cut else None,
        "reown_on_cut": str(reown_on_cut) if reown_on_cut else None,
        "unlink_on_cut": str(unlink_on_cut) if unlink_on_cut else None,
        "chunk_durations": list(chunk_durations) if chunk_durations is not None else None,
        "chunk_indices": list(chunk_indices) if chunk_indices is not None else None,
        "unlink_on_probe": str(unlink_on_probe) if unlink_on_probe else None,
        "chmod0_on_probe": str(chmod0_on_probe) if chmod0_on_probe else None,
    }
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def _make_fake_media_tools(tools_dir):
    """Create portable Python stand-in ffprobe and ffmpeg scripts that log calls and build real WAV chunks."""
    tools_dir.mkdir(parents=True, exist_ok=True)
    inv_log = tools_dir / "invocations.jsonl"
    ffprobe_exe = tools_dir / "ffprobe"
    ffmpeg_exe = tools_dir / "ffmpeg"

    ffprobe_exe.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "inp = sys.argv[-1]\n"
        "rec = {'tool': 'ffprobe', 'argv': sys.argv[1:], 'input': inp, 'islink': os.path.islink(inp), "
        "'parent_mode': os.stat(os.path.dirname(inp)).st_mode & 0o777}\n"
        f"open({str(inv_log)!r}, 'a', encoding='utf-8').write(json.dumps(rec) + '\\n')\n"
        "try:\n"
        "    spec = json.loads(open(inp, 'rb').read().decode('utf-8'))\n"
        "except Exception:\n"
        "    sys.stderr.write('moov atom not found\\n')\n"
        "    sys.exit(1)\n"
        "if spec.get('unlink_on_probe'):\n"
        "    os.unlink(spec['unlink_on_probe'])\n"
        "    sys.stderr.write('input vanished\\n')\n"
        "    sys.exit(1)\n"
        "if spec.get('chmod0_on_probe'):\n"
        "    os.chmod(spec['chmod0_on_probe'], 0)\n"
        "    sys.stderr.write('permission denied\\n')\n"
        "    sys.exit(1)\n"
        "if spec.get('probe_signal'):\n"
        "    os.kill(os.getpid(), spec['probe_signal'])\n"
        "if spec.get('no_index'):\n"
        "    sys.stderr.write('moov atom not found\\n')\n"
        "    sys.exit(1)\n"
        "streams = []\n"
        "if spec.get('has_audio', True):\n"
        "    streams.append({'index': len(streams), 'codec_type': 'audio', 'codec_name': 'aac', "
        "**({'start_time': '0.0', 'duration': str(spec['audio_s'])} if spec.get('audio_s') else {})})\n"
        "if spec.get('subtitle') is not None:\n"
        "    streams.append({'index': len(streams), 'codec_type': 'subtitle', "
        "'codec_name': spec.get('subtitle_codec', 'mov_text')})\n"
        "fmt = {'duration': str(spec['duration']) if spec.get('duration') is not None else 'N/A'}\n"
        "if spec.get('creation_time'):\n"
        "    fmt['tags'] = {'creation_time': spec['creation_time']}\n"
        "print(json.dumps({'format': fmt, 'streams': streams}))\n",
        encoding="utf-8",
    )
    ffprobe_exe.chmod(0o755)

    ffmpeg_exe.write_text(
        f"#!{sys.executable}\n"
        "import json, math, os, sys, wave\n"
        "args = sys.argv[1:]\n"
        "inp = args[args.index('-i') + 1]\n"
        "out = args[-1]\n"
        "rec = {'tool': 'ffmpeg', 'argv': args, 'input': inp, 'islink': os.path.islink(inp), "
        "'parent_mode': os.stat(os.path.dirname(inp)).st_mode & 0o777}\n"
        f"open({str(inv_log)!r}, 'a', encoding='utf-8').write(json.dumps(rec) + '\\n')\n"
        "try:\n"
        "    spec = json.loads(open(inp, 'rb').read().decode('utf-8'))\n"
        "except OSError:\n"
        "    sys.stderr.write('input unreadable\\n')\n"
        "    sys.exit(1)\n"
        "if spec.get('mutate_on_cut'):\n"
        "    with open(spec['mutate_on_cut'], 'ab') as fh:\n"
        "        fh.write(b' ')\n"
        "if spec.get('unlink_on_cut'):\n"
        "    os.unlink(spec['unlink_on_cut'])\n"
        "if spec.get('reown_on_cut'):\n"
        "    p = spec['reown_on_cut']\n"
        "    row = json.loads(open(p, encoding='utf-8').read())\n"
        "    row['owner'] = 'skipped'\n"
        "    open(p, 'w', encoding='utf-8').write(json.dumps(row))\n"
        "if '-f' in args and args[args.index('-f') + 1] == 'srt':\n"
        "    open(out, 'w', encoding='utf-8').write(spec.get('subtitle') or '')\n"
        "    if spec.get('sub_fail'):\n"
        "        sys.exit(1)\n"
        "    sys.exit(0)\n"
        "sys.stderr.write(spec.get('cut_says') or '')\n"
        "if spec.get('chunk_durations'):\n"
        "    pieces = [float(x) for x in spec['chunk_durations']]\n"
        "else:\n"
        "    seg = int(args[args.index('-segment_time') + 1])\n"
        "    dur = float(spec['duration'])\n"
        "    rem = dur\n"
        "    pieces = []\n"
        "    while rem > 1e-6 or not pieces:\n"
        "        piece = min(float(seg), rem) if rem > 0 else 0.1\n"
        "        pieces.append(piece)\n"
        "        rem = max(0.0, rem - piece)\n"
        "indices = spec.get('chunk_indices') or list(range(len(pieces)))\n"
        "for seg_idx, piece in zip(indices, pieces):\n"
        "    path = out % int(seg_idx)\n"
        "    frames = max(1, int(round(piece * 16000)))\n"
        "    with wave.open(path, 'wb') as wf:\n"
        "        wf.setnchannels(1)\n"
        "        wf.setsampwidth(2)\n"
        "        wf.setframerate(16000)\n"
        "        wf.writeframes(b'\\x00\\x00' * frames)\n",
        encoding="utf-8",
    )
    ffmpeg_exe.chmod(0o755)
    return ffprobe_exe, ffmpeg_exe, inv_log


class RecordingCutTests(unittest.TestCase):
    """Portable cases for `lib/reccutlib.py` (S2): own-only gate, whole-file rule, sync waits, parts & versions."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        self.state = self.root / "rec-state"
        self.log = self.root / "logs" / "recordings.log"
        self.ffprobe, self.ffmpeg, self.inv_log = _make_fake_media_tools(self.root / "tools")
        self.t0 = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.timezone.utc)

    def tearDown(self):
        self.td.cleanup()

    def _seed_row(self, rid, owner="own", **extra):
        row = {
            "id": rid,
            "kind": "event",
            "start": "2026-12-30T10:00:00Z",
            "end": "2026-12-30T11:00:00Z",
            "conference": True,
            "recorded": True,
            "owner": owner,
            "owner_by": "rule",
            "ask_reasons": [] if owner == "own" else ["unplaced_guest"],
            "attachments": [],
            "counts": {"recordings": 1, "notes": 0, "attendees": 1},
            "first_seen": "2026-12-30T11:05:00Z",
            "updated": "2026-12-30T11:05:00Z",
        }
        row.update(extra)
        recordingslib.write_json_0600(self.state / "meetings" / (rid + ".json"), row)
        return row

    def _row(self, rid):
        return json.loads((self.state / "meetings" / (rid + ".json")).read_text(encoding="utf-8"))

    def _add(self, rid, path, now=None, **kw):
        kw.setdefault("state_dir", self.state)
        kw.setdefault("log_path", self.log)
        kw.setdefault("ffmpeg_bin", str(self.ffmpeg))
        kw.setdefault("ffprobe_bin", str(self.ffprobe))
        return reccutlib.add_recording(rid, path, now=now or self.t0, **kw)

    def _cut_whole(self, rid, path, t_start=None, **kw):
        t = t_start or self.t0
        r1 = self._add(rid, path, now=t, **kw)
        self.assertEqual((r1["status"], r1["reason"]), ("wait", "first_look"))
        return self._add(rid, path, now=t + datetime.timedelta(seconds=reccutlib.WHOLE_WAIT_S), **kw)

    def test_refuses_non_own_before_opening_file_and_hides_canary(self):
        canary = "Quartz Lantern Confidential 7412"
        media = self.root / (canary + ".mp4")
        _write_fake_media(media, duration=4.0)
        for owner, rid in (("ask", "rec-1111111111111111"), ("acme", "rec-2222222222222222"),
                           ("skipped", "rec-3333333333333333")):
            self._seed_row(rid, owner=owner)
            real_stat = os.stat
            real_open = os.open

            def _guard_stat(p, *a, **kw):
                if canary in str(p):
                    raise AssertionError("stat must not touch file for non-own meeting")
                return real_stat(p, *a, **kw)

            def _guard_open(p, *a, **kw):
                if canary in str(p):
                    raise AssertionError("open must not touch file for non-own meeting")
                return real_open(p, *a, **kw)

            with unittest.mock.patch("os.stat", side_effect=_guard_stat), \
                 unittest.mock.patch("os.open", side_effect=_guard_open):
                with self.assertRaises(reccutlib.CutRefused) as ctx:
                    self._add(rid, media)
            self.assertNotIn(canary, str(ctx.exception))
        # Unknown and malformed ids are also refused before touching file
        for bad in ("rec-9999999999999999", "bad-id"):
            with self.assertRaises(reccutlib.CutRefused) as ctx:
                self._add(bad, media)
            self.assertNotIn(canary, str(ctx.exception))
        self.assertFalse(self.inv_log.exists())
        self.assertNotIn(canary, self.log.read_text(encoding="utf-8"))

    def test_whole_file_two_looks_and_unfinished_sync_waits(self):
        rid = "rec-aaaaaaaaaaaaaaaa"
        self._seed_row(rid, owner="own")

        # 1. Two-looks rule: first look -> settling at 599 s & backwards clock -> cut at 600 s
        good = self.root / "good.mp4"
        _write_fake_media(good, duration=7.5, subtitle="1\n00:00:00,500 --> 00:00:02,500\nRobin: Done.\n")
        r1 = self._add(rid, good, part_id="p-good", now=self.t0, chunk_seconds=3)
        self.assertEqual((r1["status"], r1["reason"]), ("wait", "first_look"))
        r_back = self._add(rid, good, part_id="p-good", now=self.t0 - datetime.timedelta(seconds=5), chunk_seconds=3)
        self.assertEqual((r_back["status"], r_back["reason"]), ("wait", "settling"))
        r_early = self._add(rid, good, part_id="p-good", now=self.t0 + datetime.timedelta(seconds=599), chunk_seconds=3)
        self.assertEqual((r_early["status"], r_early["reason"]), ("wait", "settling"))
        self.assertFalse(self.inv_log.exists())
        r_ok = self._add(rid, good, part_id="p-good", now=self.t0 + datetime.timedelta(seconds=600), chunk_seconds=3)
        self.assertEqual((r_ok["status"], r_ok["chunks"], r_ok["has_captions"]), ("cut", 3, True))

        # 2. Growing file resets the 10-minute timer and says growing
        grow = self.root / "growing.mp4"
        _write_fake_media(grow, duration=4.0, extra_pad="a")
        self.assertEqual(self._add(rid, grow, part_id="p-grow", now=self.t0)["reason"], "first_look")
        _write_fake_media(grow, duration=4.0, extra_pad="aaaa-more-bytes")
        rg = self._add(rid, grow, part_id="p-grow", now=self.t0 + datetime.timedelta(seconds=600))
        self.assertEqual((rg["status"], rg["reason"]), ("wait", "growing"))
        self.assertIn("growing", rg["message"])
        rs = self._add(rid, grow, part_id="p-grow", now=self.t0 + datetime.timedelta(seconds=1199))
        self.assertEqual((rs["status"], rs["reason"]), ("wait", "settling"))
        rd = self._add(rid, grow, part_id="p-grow", now=self.t0 + datetime.timedelta(seconds=1200))
        self.assertEqual(rd["status"], "cut")

        # 3. File without its index (moov atom missing / duration N/A) waits and says index
        no_idx = self.root / "noindex.mp4"
        _write_fake_media(no_idx, duration=4.0, no_index=True)
        r_ni = self._cut_whole(rid, no_idx, part_id="p-noidx")
        self.assertEqual((r_ni["status"], r_ni["reason"]), ("wait", "no_index"))
        self.assertIn("index", r_ni["message"])
        no_dur = self.root / "nodur.mp4"
        _write_fake_media(no_dur, duration=None)
        r_nd = self._cut_whole(rid, no_dur, part_id="p-nodur")
        self.assertEqual((r_nd["status"], r_nd["reason"]), ("wait", "no_index"))

        # 4. "not downloaded": 0-byte, sparse >= 4 KiB (st_blocks == 0), .icloud, macOS SF_DATALESS, ETIMEDOUT
        empty = self.root / "empty.mp4"
        empty.write_bytes(b"")
        r_e = self._add(rid, empty, part_id="p-empty")
        self.assertEqual((r_e["status"], r_e["reason"]), ("wait", "not_downloaded"))
        self.assertIn("not downloaded", r_e["message"])

        sparse = self.root / "sparse.mp4"
        with open(sparse, "wb") as fh:
            fh.truncate(8192)
        if getattr(os.stat(sparse), "st_blocks", 1) == 0:
            r_sp = self._add(rid, sparse, part_id="p-sparse")
            self.assertEqual((r_sp["status"], r_sp["reason"]), ("wait", "not_downloaded"))

        icloud = self.root / ".meeting.mp4.icloud"
        icloud.write_bytes(b"placeholder")
        r_ic = self._add(rid, icloud, part_id="p-icloud")
        self.assertEqual((r_ic["status"], r_ic["reason"]), ("wait", "not_downloaded"))

        # Missing target whose sibling `.meeting.mp4.icloud` exists waits as not_downloaded
        evicted_target = self.root / "meeting.mp4"
        self.assertFalse(evicted_target.exists())
        r_ev = self._add(rid, evicted_target, part_id="p-evicted")
        self.assertEqual((r_ev["status"], r_ev["reason"]), ("wait", "not_downloaded"))

        # Nonexistent `.ghost.mp4.icloud` with no file on disk is refused, never waits forever
        with self.assertRaises(reccutlib.CutRefused):
            self._add(rid, self.root / ".ghost.mp4.icloud", part_id="p-ghost")

        # Simulated macOS SF_DATALESS must wait BEFORE os.open is called
        dl_st = types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o644, st_size=4096, st_blocks=8,
            st_mtime_ns=1, st_dev=1, st_ino=1, st_flags=reccutlib.SF_DATALESS,
        )
        real_stat = os.stat
        real_open = os.open
        good_names = {str(good), os.path.realpath(str(good))}

        def _dl_stat(p, *a, **kw):
            if str(p) in good_names:
                return dl_st
            return real_stat(p, *a, **kw)

        def _no_open(p, *a, **kw):
            if str(p) in good_names:
                raise AssertionError("SF_DATALESS file must not be opened")
            return real_open(p, *a, **kw)

        with unittest.mock.patch("os.stat", side_effect=_dl_stat), \
             unittest.mock.patch("os.open", side_effect=_no_open):
            r_dl = self._add(rid, good, part_id="p-dl")
        self.assertEqual((r_dl["status"], r_dl["reason"]), ("wait", "not_downloaded"))

        def _to_open(p, *a, **kw):
            if str(p) in good_names:
                raise OSError(errno.ETIMEDOUT, "timed out")
            return real_open(p, *a, **kw)

        with unittest.mock.patch("os.open", side_effect=_to_open):
            r_to = self._add(rid, good, part_id="p-to")
        self.assertEqual((r_to["status"], r_to["reason"]), ("wait", "not_downloaded"))

        # 5. "not permitted": PermissionError on open and stat waits and says not permitted
        if os.geteuid() != 0:
            unreadable = self.root / "unreadable.mp4"
            _write_fake_media(unreadable, duration=4.0)
            unreadable.chmod(0o000)
            try:
                r_np = self._add(rid, unreadable, part_id="p-np")
                self.assertEqual((r_np["status"], r_np["reason"]), ("wait", "not_permitted"))
                self.assertIn("not permitted", r_np["message"])
            finally:
                unreadable.chmod(0o600)

        def _perm_stat(p, *a, **kw):
            if str(p) in good_names:
                raise PermissionError("denied")
            return real_stat(p, *a, **kw)

        with unittest.mock.patch("os.stat", side_effect=_perm_stat):
            r_np2 = self._add(rid, good, part_id="p-np2")
        self.assertEqual((r_np2["status"], r_np2["reason"]), ("wait", "not_permitted"))

    def test_parts_ordering_dedup_new_version_late_captions_and_plan_preservation(self):
        rid = "rec-bbbbbbbbbbbbbbbb"
        self._seed_row(rid, owner="own", actions=[{"key": "act-keep-1", "what": "send deck"}])

        # Part B starts later, added first; Part A starts earlier, added second -> ordered [A, B]
        p_b = self.root / "part-b.mp4"
        p_a = self.root / "part-a.mp4"
        _write_fake_media(p_b, duration=4.0, creation_time="2026-12-30T10:30:00Z", subtitle=None, extra_pad="b")
        _write_fake_media(p_a, duration=5.0, creation_time="2026-12-30T10:00:00Z", subtitle=None, extra_pad="a")

        rb = self._cut_whole(rid, p_b, part_id="drv-b", chunk_seconds=3)
        self.assertEqual((rb["status"], rb["version"], rb["has_captions"]), ("cut", 1, False))
        ra = self._cut_whole(rid, p_a, part_id="drv-a", chunk_seconds=3)
        self.assertEqual((ra["status"], ra["version"], ra["has_captions"], ra["parts_total"]), ("cut", 1, False, 2))

        row = self._row(rid)
        self.assertEqual([p["started"] for p in row["parts"]], ["2026-12-30T10:00:00Z", "2026-12-30T10:30:00Z"])
        self.assertEqual([p["part_id"] for p in row["parts"]],
                         [reccutlib.part_key_for("drv-a"), reccutlib.part_key_for("drv-b")])
        self.assertIsNone(row["parts"][0]["captions_file"])

        # Whole file with no caption stream never invokes subtitle ffmpeg
        inv_before = [json.loads(l) for l in self.inv_log.read_text(encoding="utf-8").splitlines()]
        self.assertFalse(any("-f" in rec["argv"] and "srt" in rec["argv"] for rec in inv_before))

        # Equal bytes once: copy at another path & part_id returns duplicate and adds no part
        p_a_copy = self.root / "copy-of-a.mp4"
        p_a_copy.write_bytes(p_a.read_bytes())
        r_dup = self._cut_whole(rid, p_a_copy, part_id="drv-a-copy", t_start=self.t0 + datetime.timedelta(hours=1))
        self.assertEqual((r_dup["status"], r_dup["part_id"], r_dup["version"]),
                         ("duplicate", reccutlib.part_key_for("drv-a"), 1))
        self.assertEqual(len(self._row(rid)["parts"]), 2)
        self.assertEqual(len(self.inv_log.read_text(encoding="utf-8").splitlines()), len(inv_before))

        # New bytes under known id `drv-a` with late captions -> v2 replaces v1, keeps started & action keys
        v1_dir = reccutlib.work_dir(self.state, rid) / "parts" / reccutlib.part_key_for("drv-a") / "v1"
        self.assertTrue(v1_dir.is_dir())
        p_a_v2 = self.root / "part-a-with-captions.mp4"
        _write_fake_media(
            p_a_v2, duration=5.0, creation_time=None, extra_pad="a-v2-captions",
            subtitle="1\n00:00:01,000 --> 00:00:04,000\nRobin: I will share the deck.\n",
        )
        rv2 = self._cut_whole(rid, p_a_v2, part_id="drv-a", t_start=self.t0 + datetime.timedelta(hours=2), chunk_seconds=3)
        self.assertEqual((rv2["status"], rv2["version"], rv2["replaced_version"], rv2["has_captions"]),
                         ("cut", 2, 1, True))
        self.assertFalse(v1_dir.exists())

        row2 = self._row(rid)
        self.assertEqual(len(row2["parts"]), 2)
        self.assertEqual(row2["actions"], [{"key": "act-keep-1", "what": "send deck"}])
        pa_entry = row2["parts"][0]
        self.assertEqual((pa_entry["version"], pa_entry["started"], pa_entry["has_captions"]),
                         (2, "2026-12-30T10:00:00Z", True))
        self.assertEqual(len(pa_entry["prior_versions"]), 1)
        self.assertEqual(pa_entry["prior_versions"][0]["version"], 1)
        cap_path = reccutlib.work_dir(self.state, rid) / pa_entry["captions_file"]
        self.assertIn("I will share the deck.", cap_path.read_text(encoding="utf-8"))

        # Re-adding the superseded v1 bytes does not duplicate or downgrade v2
        r_old = self._cut_whole(rid, p_a, part_id="drv-a-stale", t_start=self.t0 + datetime.timedelta(hours=3))
        self.assertEqual((r_old["status"], r_old["part_id"], r_old["version"]),
                         ("duplicate", reccutlib.part_key_for("drv-a"), 2))
        self.assertEqual(len(self._row(rid)["parts"]), 2)

        # Re-running recordingslib.plan() preserves cut `parts` and extra keys on the row
        ev = _ev("e-keep", "uid-keep-parts@cal", "Own meeting", CAL_A, end_ago_h=2)
        keep_id = recordingslib.opaque_id(recordingslib.invite_key(ev))
        cfg = self.root / "plan-cfg"
        own_f = cfg / "sextant" / "recordings-own"
        repos_f = cfg / "wharf" / "repos.json"
        own_f.parent.mkdir(parents=True, exist_ok=True)
        repos_f.parent.mkdir(parents=True, exist_ok=True)
        own_f.write_text(FRIEND + "\n", encoding="utf-8")
        repos_f.write_text(json.dumps({"repos": {}, "scopes": {}}), encoding="utf-8")
        recordingslib.plan({CAL_A: [ev], CAL_B: []}, CAL_SOURCES, [], [], common_mod=_SUITE_COMMON,
                           now=NOW, state_dir=self.state, own_list_path=own_f, repos_path=repos_f)
        self.assertEqual(self._cut_whole(keep_id, p_a, part_id="drv-keep")["status"], "cut")
        recordingslib.plan({CAL_A: [ev], CAL_B: []}, CAL_SOURCES, [], [], common_mod=_SUITE_COMMON,
                           now=NOW, state_dir=self.state, own_list_path=own_f, repos_path=repos_f)
        self.assertEqual(len(self._row(keep_id)["parts"]), 1)

    def test_a_given_start_corrects_the_order_and_outlives_a_new_version(self):
        rid = "rec-5151515151515151"
        self._seed_row(rid, owner="own")
        first, second = self.root / "one.mp4", self.root / "two.mp4"
        _write_fake_media(first, duration=4.0, extra_pad="one")
        _write_fake_media(second, duration=4.0, extra_pad="two")
        at = datetime.datetime(2026, 12, 30, 12, 0, tzinfo=datetime.timezone.utc).timestamp()
        os.utime(first, (at, at))                 # downloaded last, so its guessed start is the later one
        os.utime(second, (at - 3600, at - 3600))
        for path, part in ((first, "p1"), (second, "p2")):
            self.assertEqual(self._cut_whole(rid, path, part_id=part)["status"], "cut")
        one, two = reccutlib.part_key_for("p1"), reccutlib.part_key_for("p2")

        def order():
            return [p["part_id"] for p in self._row(rid)["parts"]]

        self.assertEqual(order(), [two, one])
        # The same file again with its real start: nothing is cut twice, the order is put right and the line says so
        res = self._add(rid, first, part_id="p1", started="2026-12-30T10:00:00Z")
        self.assertEqual((res["status"], res["started"]), ("duplicate", "2026-12-30T10:00:00Z"))
        self.assertIn("started=2026-12-30T10:00:00Z", reccutlib.format_add(res))
        self.assertEqual(order(), [one, two])
        # The same bytes under another id correct the part that holds them
        copy = self.root / "copy.mp4"
        copy.write_bytes(second.read_bytes())
        self._cut_whole(rid, copy, part_id="p2-copy", started="2026-12-30T09:00:00Z")
        self.assertEqual(order(), [two, one])
        # ... but not a start already given for that part
        self._add(rid, copy, part_id="p2-copy", started="2026-12-30T11:00:00Z")
        self.assertEqual(order(), [two, one])
        # With no start given a look changes nothing
        before = self._row(rid)
        self._add(rid, first, part_id="p1")
        self.assertEqual(self._row(rid), before)
        # A later version's own creation time does not undo the start a person gave; a new given one does
        late = self.root / "one-late.mp4"
        _write_fake_media(late, duration=4.0, extra_pad="one-late", creation_time="2026-12-30T08:00:00Z")
        res = self._cut_whole(rid, late, part_id="p1", t_start=self.t0 + datetime.timedelta(hours=1))
        self.assertEqual((res["status"], res["version"], res["started"]), ("cut", 2, "2026-12-30T10:00:00Z"))
        self.assertIn("started=2026-12-30T10:00:00Z", reccutlib.format_add(res))
        self._add(rid, late, part_id="p1", started="2026-12-30T08:30:00Z", now=self.t0 + datetime.timedelta(hours=2))
        self.assertEqual(order(), [one, two])

    def test_opaque_link_0700_permissions_midcut_changes_and_bitmap_subs(self):
        rid = "rec-cccccccccccccccc"
        self._seed_row(rid, owner="own")
        canary = "Quartz Lantern Unlisted 8831"
        media = self.root / (canary + ".canaryext")
        _write_fake_media(media, duration=4.0, subtitle="1\n00:00:00,000 --> 00:00:02,000\nAlex: Hello.\n")

        old_umask = os.umask(0o002)
        try:
            res = self._cut_whole(rid, media, chunk_seconds=2)
        finally:
            os.umask(old_umask)
        self.assertEqual((res["status"], res["chunks"], res["has_captions"]), ("cut", 2, True))

        # Every ffprobe/ffmpeg invocation used an opaque symlink inside a 0700 staging dir, never the canary
        invs = [json.loads(l) for l in self.inv_log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(invs), 3)
        for inv in invs:
            self.assertTrue(inv["islink"])
            self.assertEqual(inv["parent_mode"], 0o700)
            self.assertRegex(Path(inv["input"]).name, r"^in-[0-9a-f]{16}\.media$")
            self.assertNotIn(canary, json.dumps(inv))

        # Work dirs are 0700, chunk & caption files are 0600, no staging dirs left behind
        wdir = reccutlib.work_dir(self.state, rid)
        self.assertEqual(list(wdir.glob(".staging-*")), [])
        for d in (self.state, self.state / "work", wdir, wdir / "parts",
                  wdir / "parts" / res["part_id"], wdir / "parts" / res["part_id"] / "v1"):
            self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700)
        row = self._row(rid)
        part = row["parts"][0]
        for ch in part["chunks"]:
            cf = wdir / ch["file"]
            self.assertEqual(stat.S_IMODE(os.stat(cf).st_mode), 0o600)
            with wave.open(str(cf), "rb") as wf:
                self.assertEqual((wf.getnchannels(), wf.getsampwidth(), wf.getframerate()), (1, 2, 16000))
        self.assertEqual(stat.S_IMODE(os.stat(wdir / part["captions_file"]).st_mode), 0o600)
        self.assertNotIn(canary, json.dumps(row) + self.log.read_text(encoding="utf-8"))

        # Bitmap subtitle codec is skipped cleanly without failing
        bmp = self.root / "bitmap-sub.mp4"
        _write_fake_media(bmp, duration=3.0, subtitle="bitmap", subtitle_codec="hdmv_pgs_subtitle", extra_pad="bmp")
        rbmp = self._cut_whole(rid, bmp, part_id="p-bmp")
        self.assertEqual((rbmp["status"], rbmp["has_captions"]), ("cut", False))

        # File mutated during FFmpeg cut is discarded and waits as growing
        mut = self.root / "mutating.mp4"
        _write_fake_media(mut, duration=3.0, mutate_on_cut=mut, extra_pad="mut")
        rmut = self._cut_whole(rid, mut, part_id="p-mut")
        self.assertEqual((rmut["status"], rmut["reason"]), ("wait", "growing"))
        self.assertEqual(list(wdir.glob(".staging-*")), [])

        # Ownership turned skipped mid-cut is refused before committing
        reown = self.root / "reown.mp4"
        _write_fake_media(reown, duration=3.0, reown_on_cut=self.state / "meetings" / (rid + ".json"), extra_pad="reown")
        with self.assertRaises(reccutlib.CutRefused):
            self._cut_whole(rid, reown, part_id="p-reown")
        self.assertEqual(list(wdir.glob(".staging-*")), [])

    def test_intervening_waits_clear_pending_relative_paths_and_chunk_end_monotonic(self):
        rid = "rec-eeeeeeeeeeeeeeee"
        self._seed_row(rid, owner="own")

        # 1. Intervening not_downloaded clears pending_looks so restored matching size/mtime restarts 10-min wait
        flaky = self.root / "flaky.mp4"
        _write_fake_media(flaky, duration=4.0, extra_pad="v1-data")
        st1 = os.stat(flaky)
        self.assertEqual(self._add(rid, flaky, part_id="p-flaky", now=self.t0)["reason"], "first_look")
        flaky.write_bytes(b"")
        r_down = self._add(rid, flaky, part_id="p-flaky", now=self.t0 + datetime.timedelta(seconds=300))
        self.assertEqual((r_down["status"], r_down["reason"]), ("wait", "not_downloaded"))
        self.assertNotIn(reccutlib.part_key_for("p-flaky"), self._row(rid).get("pending_looks") or {})
        _write_fake_media(flaky, duration=4.0, extra_pad="v2-data")
        self.assertEqual(os.stat(flaky).st_size, st1.st_size)
        os.utime(flaky, ns=(st1.st_atime_ns, st1.st_mtime_ns))
        r_restart = self._add(rid, flaky, part_id="p-flaky", now=self.t0 + datetime.timedelta(seconds=600))
        self.assertEqual((r_restart["status"], r_restart["reason"]), ("wait", "first_look"))

        # 2. Unlinked mid-cut clears pending_looks on disk so recreating with matching size/mtime waits fresh
        vanish = self.root / "vanish.mp4"
        _write_fake_media(vanish, duration=3.0, unlink_on_cut=vanish, extra_pad="vanish-a")
        st_v = os.stat(vanish)
        r_van = self._cut_whole(rid, vanish, part_id="p-vanish", t_start=self.t0)
        self.assertEqual((r_van["status"], r_van["reason"]), ("wait", "growing"))
        self.assertNotIn(reccutlib.part_key_for("p-vanish"), self._row(rid).get("pending_looks") or {})
        _write_fake_media(vanish, duration=3.0, extra_pad="vanish-b")
        os.utime(vanish, ns=(st_v.st_atime_ns, st_v.st_mtime_ns))
        r_van2 = self._add(rid, vanish, part_id="p-vanish", now=self.t0 + datetime.timedelta(seconds=601))
        self.assertEqual((r_van2["status"], r_van2["reason"]), ("wait", "first_look"))

        # 3. Post-cut PermissionError clears pending_looks on disk
        perm_f = self.root / "post-perm.mp4"
        _write_fake_media(perm_f, duration=3.0, extra_pad="post-perm")
        self.assertEqual(self._add(rid, perm_f, part_id="p-pperm", now=self.t0)["reason"], "first_look")
        real_stat = os.stat
        calls = [0]
        perm_names = {str(perm_f), os.path.realpath(str(perm_f))}

        def _deny_post_stat(p, *a, **kw):
            if str(p) in perm_names:
                calls[0] += 1
                # Look 2 calls os.stat in _inspect_file (1), _hash_file (2), then post-cut (3)
                if calls[0] >= 3:
                    raise PermissionError("denied after cut")
            return real_stat(p, *a, **kw)

        with unittest.mock.patch("os.stat", side_effect=_deny_post_stat):
            r_pp = self._add(rid, perm_f, part_id="p-pperm", now=self.t0 + datetime.timedelta(seconds=600))
        self.assertEqual((r_pp["status"], r_pp["reason"]), ("wait", "not_permitted"))
        self.assertNotIn(reccutlib.part_key_for("p-pperm"), self._row(rid).get("pending_looks") or {})

        # 4. Relative state_dir and relative ffprobe/ffmpeg paths cut cleanly under staging cwd
        rel_cwd = self.root / "rel-work"
        rel_cwd.mkdir()
        rel_state = rel_cwd / "rel-state"
        _make_fake_media_tools(rel_cwd / "tools")
        recordingslib.write_json_0600(rel_state / "meetings" / (rid + ".json"), {
            "id": rid, "kind": "event", "owner": "own", "owner_by": "rule", "ask_reasons": [],
            "attachments": [], "start": "2026-12-30T10:00:00Z", "end": "2026-12-30T11:00:00Z",
        })
        rel_media = rel_cwd / "clip.mp4"
        _write_fake_media(rel_media, duration=4.0, subtitle="1\n00:00:00,000 --> 00:00:01,000\nRobin: Ok.\n")
        prev_cwd = os.getcwd()
        os.chdir(rel_cwd)
        try:
            r_rel1 = reccutlib.add_recording(
                rid, Path("clip.mp4"), part_id="p-rel", now=self.t0,
                state_dir=Path("rel-state"), log_path=self.log,
                ffmpeg_bin="tools/ffmpeg", ffprobe_bin="tools/ffprobe",
            )
            self.assertEqual((r_rel1["status"], r_rel1["reason"]), ("wait", "first_look"))
            r_rel2 = reccutlib.add_recording(
                rid, Path("clip.mp4"), part_id="p-rel",
                now=self.t0 + datetime.timedelta(seconds=reccutlib.WHOLE_WAIT_S),
                state_dir=Path("rel-state"), log_path=self.log,
                ffmpeg_bin="tools/ffmpeg", ffprobe_bin="tools/ffprobe",
            )
        finally:
            os.chdir(prev_cwd)
        self.assertEqual((r_rel2["status"], r_rel2["has_captions"]), ("cut", True))

        # 5. Packet-boundary WAV chunks summing past container duration_s keep start_s <= end_s
        over = self.root / "packet-overrun.mp4"
        _write_fake_media(over, duration=6.0, chunk_durations=[3.008, 3.008, 0.064], extra_pad="overrun")
        r_ov = self._cut_whole(rid, over, part_id="p-overrun", chunk_seconds=3)
        self.assertEqual((r_ov["status"], r_ov["chunks"]), ("cut", 3))
        over_part = next(p for p in self._row(rid)["parts"] if p["part_id"] == reccutlib.part_key_for("p-overrun"))
        for ch in over_part["chunks"]:
            self.assertLessEqual(ch["start_s"], ch["end_s"], ch)
        self.assertEqual((over_part["chunks"][-1]["start_s"], over_part["chunks"][-1]["end_s"]), (6.016, 6.08))

    def test_symlink_parent_resolution_numeric_chunks_and_duration_bounds(self):
        rid = "rec-f1f1f1f1f1f1f1f1"
        self._seed_row(rid, owner="own")

        # 1. Numeric chunk sorting past chunk-9999 keeps order and monotonic timestamps
        hi = self.root / "many-chunks.mp4"
        _write_fake_media(
            hi, duration=4.0, chunk_durations=[1.0, 1.0, 1.0, 1.0],
            chunk_indices=[0, 1, 9999, 10000], extra_pad="hi-idx",
        )
        r_hi = self._cut_whole(rid, hi, part_id="p-hi", chunk_seconds=1)
        self.assertEqual((r_hi["status"], r_hi["chunks"]), ("cut", 4))
        hi_part = next(p for p in self._row(rid)["parts"] if p["part_id"] == reccutlib.part_key_for("p-hi"))
        self.assertEqual(
            [Path(c["file"]).name for c in hi_part["chunks"]],
            ["chunk-0000.wav", "chunk-0001.wav", "chunk-9999.wav", "chunk-10000.wav"],
        )
        self.assertEqual([(c["index"], c["start_s"], c["end_s"]) for c in hi_part["chunks"]],
                         [(0, 0.0, 1.0), (1, 1.0, 2.0), (2, 2.0, 3.0), (3, 3.0, 4.0)])

        # 2. Unbounded container duration from ffprobe returns wait/no_index (no OverflowError)
        huge = self.root / "huge-duration.mp4"
        _write_fake_media(huge, duration=1e15, extra_pad="huge")
        r_huge = self._cut_whole(rid, huge, part_id="p-huge")
        self.assertEqual((r_huge["status"], r_huge["reason"]), ("wait", "no_index"))
        fallback = reccutlib._resolve_part_started(
            None, {"duration_s": 1e15, "creation_time": None}, None,
            os.stat(huge), fallback_iso="2026-12-30T12:00:00Z",
        )
        self.assertEqual(fallback, "2026-12-30T12:00:00Z")

        # 3. Kernel-order path resolution past directory symlink `u/link -> real/sub`
        u_dir = self.root / "u"
        real_dir = self.root / "real"
        (real_dir / "sub").mkdir(parents=True)
        u_dir.mkdir(parents=True)
        os.symlink(str(real_dir / "sub"), str(u_dir / "link"))

        # (a) Split-brain guard: `u/link/../meeting.mp4` must cut `real/meeting.mp4`, never `u/meeting.mp4`
        real_m = real_dir / "meeting.mp4"
        wrong_m = u_dir / "meeting.mp4"
        _write_fake_media(real_m, duration=4.0, subtitle="1\n00:00:00,000 --> 00:00:02,000\nReal caption.\n", extra_pad="real")
        _write_fake_media(wrong_m, duration=9.0, subtitle="1\n00:00:00,000 --> 00:00:02,000\nWRONG SECRET FILE\n", extra_pad="wrong")
        via_link = u_dir / "link" / ".." / "meeting.mp4"
        r_sym = self._cut_whole(rid, via_link, part_id="p-sym")
        self.assertEqual((r_sym["status"], r_sym["duration_s"], r_sym["has_captions"]), ("cut", 4.0, True))
        sym_part = next(p for p in self._row(rid)["parts"] if p["part_id"] == reccutlib.part_key_for("p-sym"))
        cap_txt = (reccutlib.work_dir(self.state, rid) / sym_part["captions_file"]).read_text(encoding="utf-8")
        self.assertIn("Real caption.", cap_txt)
        self.assertNotIn("WRONG SECRET FILE", cap_txt)

        # (b) Only `real/only_real.mp4` exists -> Look 2 cuts cleanly (not no_index) & part_key matches real
        only_real = real_dir / "only_real.mp4"
        _write_fake_media(only_real, duration=3.0, extra_pad="only-real")
        via_only = u_dir / "link" / ".." / "only_real.mp4"
        self.assertEqual(reccutlib.part_key_for(None, via_only), reccutlib.part_key_for(None, only_real))
        self.assertNotEqual(reccutlib.part_key_for(None, via_only), reccutlib.part_key_for(None, u_dir / "only_real.mp4"))
        r_only = self._cut_whole(rid, via_only)
        self.assertEqual((r_only["status"], r_only["duration_s"]), ("cut", 3.0))

        # (c) `state_dir` and `_resolve_tool` through `u/link/..` resolve in kernel order & keep leaf tool names
        real_state = real_dir / "state"
        recordingslib.write_json_0600(real_state / "meetings" / (rid + ".json"), {
            "id": rid, "kind": "event", "owner": "own", "owner_by": "rule", "ask_reasons": [],
            "attachments": [], "start": "2026-12-30T10:00:00Z", "end": "2026-12-30T11:00:00Z",
        })
        sym_ffprobe, _, _ = _make_fake_media_tools(real_dir / "tools")
        alias_probe = real_dir / "tools" / "ffprobe-alias"
        os.symlink(str(sym_ffprobe), str(alias_probe))
        resolved_alias = reccutlib._resolve_tool(str(u_dir / "link" / ".." / "tools" / "ffprobe-alias"), "NAVIGATE_FFPROBE", "ffprobe")
        self.assertEqual(resolved_alias, os.path.join(os.path.realpath(str(real_dir / "tools")), "ffprobe-alias"))
        via_state = u_dir / "link" / ".." / "state"
        via_probe = str(u_dir / "link" / ".." / "tools" / "ffprobe")
        via_ffmpeg = str(u_dir / "link" / ".." / "tools" / "ffmpeg")
        self.assertEqual(reccutlib.add_recording(
            rid, only_real, part_id="p-st", now=self.t0,
            state_dir=via_state, log_path=self.log, ffprobe_bin=via_probe, ffmpeg_bin=via_ffmpeg,
        )["reason"], "first_look")
        r_st = reccutlib.add_recording(
            rid, only_real, part_id="p-st", now=self.t0 + datetime.timedelta(seconds=reccutlib.WHOLE_WAIT_S),
            state_dir=via_state, log_path=self.log, ffprobe_bin=via_probe, ffmpeg_bin=via_ffmpeg,
        )
        self.assertEqual(r_st["status"], "cut")

    def test_mid_hash_mid_probe_and_mid_cut_changes_preserve_whole_file_rule(self):
        rid = "rec-f2f2f2f2f2f2f2f2"
        self._seed_row(rid, owner="own")

        # 1. Mid-hash unlink right before post-read os.stat() clears pending_looks and returns wait_s
        unhash = self.root / "mid-hash-unlink.mp4"
        _write_fake_media(unhash, duration=3.0, extra_pad="mh-u-1")
        st_u = os.stat(unhash)
        self.assertEqual(self._add(rid, unhash, part_id="p-mhu", now=self.t0)["reason"], "first_look")
        real_stat = os.stat
        u_names = {str(unhash), os.path.realpath(str(unhash))}
        u_calls = [0]

        def _unlink_on_post_hash_stat(p, *a, **kw):
            if str(p) in u_names:
                u_calls[0] += 1
                if u_calls[0] == 2:
                    unhash.unlink()
            return real_stat(p, *a, **kw)

        with unittest.mock.patch("os.stat", side_effect=_unlink_on_post_hash_stat):
            r_mhu = self._add(rid, unhash, part_id="p-mhu", now=self.t0 + datetime.timedelta(seconds=600))
        self.assertEqual((r_mhu["status"], r_mhu["reason"], r_mhu.get("wait_s")), ("wait", "growing", 600))
        self.assertNotIn(reccutlib.part_key_for("p-mhu"), self._row(rid).get("pending_looks") or {})
        _write_fake_media(unhash, duration=3.0, extra_pad="mh-u-2")
        self.assertEqual(os.stat(unhash).st_size, st_u.st_size)
        os.utime(unhash, ns=(st_u.st_atime_ns, st_u.st_mtime_ns))
        r_mhu2 = self._add(rid, unhash, part_id="p-mhu", now=self.t0 + datetime.timedelta(seconds=1200))
        self.assertEqual((r_mhu2["status"], r_mhu2["reason"]), ("wait", "first_look"))

        # 2. Mid-hash growth records fresh post-growth stat so 600 s later it cuts without a second wait
        grow_h = self.root / "mid-hash-grow.mp4"
        _write_fake_media(grow_h, duration=3.0, extra_pad="g1")
        self.assertEqual(self._add(rid, grow_h, part_id="p-mhg", now=self.t0)["reason"], "first_look")
        g_names = {str(grow_h), os.path.realpath(str(grow_h))}
        g_calls = [0]

        def _grow_on_post_hash_stat(p, *a, **kw):
            if str(p) in g_names:
                g_calls[0] += 1
                if g_calls[0] == 2:
                    _write_fake_media(grow_h, duration=3.0, extra_pad="g1-grown-longer")
            return real_stat(p, *a, **kw)

        with unittest.mock.patch("os.stat", side_effect=_grow_on_post_hash_stat):
            r_mhg = self._add(rid, grow_h, part_id="p-mhg", now=self.t0 + datetime.timedelta(seconds=600))
        self.assertEqual((r_mhg["status"], r_mhg["reason"], r_mhg.get("wait_s")), ("wait", "growing", 600))
        pend = (self._row(rid).get("pending_looks") or {})[reccutlib.part_key_for("p-mhg")]
        self.assertEqual(pend["size"], os.stat(grow_h).st_size)
        r_mhg2 = self._add(rid, grow_h, part_id="p-mhg", now=self.t0 + datetime.timedelta(seconds=1200))
        self.assertEqual(r_mhg2["status"], "cut")

        # 3. Mid-hash eviction to sibling .icloud placeholder returns not_downloaded and clears pending_looks
        ev_h = self.root / "mid-hash-evict.mp4"
        _write_fake_media(ev_h, duration=3.0, extra_pad="mhe")
        self.assertEqual(self._add(rid, ev_h, part_id="p-mhe", now=self.t0)["reason"], "first_look")
        ev_names = {str(ev_h), os.path.realpath(str(ev_h))}
        ev_calls = [0]

        def _evict_on_post_hash_stat(p, *a, **kw):
            if str(p) in ev_names:
                ev_calls[0] += 1
                if ev_calls[0] == 2:
                    ev_h.unlink()
                    (self.root / ".mid-hash-evict.mp4.icloud").write_bytes(b"placeholder")
            return real_stat(p, *a, **kw)

        with unittest.mock.patch("os.stat", side_effect=_evict_on_post_hash_stat):
            r_mhe = self._add(rid, ev_h, part_id="p-mhe", now=self.t0 + datetime.timedelta(seconds=600))
        self.assertEqual((r_mhe["status"], r_mhe["reason"]), ("wait", "not_downloaded"))
        self.assertNotIn(reccutlib.part_key_for("p-mhe"), self._row(rid).get("pending_looks") or {})

        # 4. Mid-probe unlink clears pending_looks instead of keeping expired first_seen as no_index
        mp_u = self.root / "mid-probe-unlink.mp4"
        _write_fake_media(mp_u, duration=3.0, unlink_on_probe=mp_u, extra_pad="mp-u-1")
        st_mpu = os.stat(mp_u)
        r_mpu = self._cut_whole(rid, mp_u, part_id="p-mpu", t_start=self.t0)
        self.assertEqual((r_mpu["status"], r_mpu["reason"], r_mpu.get("wait_s")), ("wait", "growing", 600))
        self.assertNotIn(reccutlib.part_key_for("p-mpu"), self._row(rid).get("pending_looks") or {})
        _write_fake_media(mp_u, duration=3.0, extra_pad="mp-u-2")
        os.utime(mp_u, ns=(st_mpu.st_atime_ns, st_mpu.st_mtime_ns))
        r_mpu2 = self._add(rid, mp_u, part_id="p-mpu", now=self.t0 + datetime.timedelta(seconds=601))
        self.assertEqual((r_mpu2["status"], r_mpu2["reason"]), ("wait", "first_look"))

        # 5. Mid-probe chmod 000 returns not_permitted and clears pending_looks (non-root)
        if os.geteuid() != 0:
            mp_p = self.root / "mid-probe-perm.mp4"
            _write_fake_media(mp_p, duration=3.0, chmod0_on_probe=mp_p, extra_pad="mp-p")
            try:
                r_mpp = self._cut_whole(rid, mp_p, part_id="p-mpp", t_start=self.t0)
                self.assertEqual((r_mpp["status"], r_mpp["reason"]), ("wait", "not_permitted"))
                self.assertNotIn(reccutlib.part_key_for("p-mpp"), self._row(rid).get("pending_looks") or {})
            finally:
                mp_p.chmod(0o600)

        # 6. Mid-cut unlink on captioned file causes subtitle ffmpeg failure -> wait/growing & clears pending
        mc_u = self.root / "mid-cut-sub-unlink.mp4"
        _write_fake_media(
            mc_u, duration=3.0, subtitle="1\n00:00:00,000 --> 00:00:01,000\nRobin: Hi.\n",
            unlink_on_cut=mc_u, extra_pad="mc-u-1",
        )
        st_mcu = os.stat(mc_u)
        r_mcu = self._cut_whole(rid, mc_u, part_id="p-mcu", t_start=self.t0)
        self.assertEqual((r_mcu["status"], r_mcu["reason"], r_mcu.get("wait_s")), ("wait", "growing", 600))
        self.assertNotIn(reccutlib.part_key_for("p-mcu"), self._row(rid).get("pending_looks") or {})
        _write_fake_media(mc_u, duration=3.0, extra_pad="mc-u-2")
        os.utime(mc_u, ns=(st_mcu.st_atime_ns, st_mcu.st_mtime_ns))
        r_mcu2 = self._add(rid, mc_u, part_id="p-mcu", now=self.t0 + datetime.timedelta(seconds=601))
        self.assertEqual((r_mcu2["status"], r_mcu2["reason"]), ("wait", "first_look"))

    def test_boundary_timestamps_percent_state_dir_fresh_clock_and_exec_oserror(self):
        rid = "rec-f3f3f3f3f3f3f3f3"
        self._seed_row(rid, owner="own")

        # 1. Boundary UTC-overflowing creation_time tags are ignored cleanly; boundary --started raises ValueError
        ovf_tag = self.root / "ovf-tag.mp4"
        _write_fake_media(ovf_tag, duration=3.0, creation_time="0001-01-01T00:00:00+02:00", extra_pad="ovf-tag")
        r_ovf = self._cut_whole(rid, ovf_tag, part_id="p-ovf-tag")
        self.assertEqual(r_ovf["status"], "cut")
        with self.assertRaises(ValueError):
            self._add(rid, ovf_tag, part_id="p-ovf-started", started="0001-01-01T00:00:00+05:00")
        with self.assertRaises(ValueError):
            self._add(rid, ovf_tag, part_id="p-ovf-started2", started="9999-12-31T23:59:59-05:00")

        # 2. Percent signs in state_dir (and direct _cut_media out_dir) do not break ffmpeg segment template
        pct_state = self.root / "100%work" / "state"
        recordingslib.write_json_0600(pct_state / "meetings" / (rid + ".json"), {
            "id": rid, "kind": "event", "owner": "own", "owner_by": "rule", "ask_reasons": [],
            "attachments": [], "start": "2026-12-30T10:00:00Z", "end": "2026-12-30T11:00:00Z",
        })
        pct_media = self.root / "pct.mp4"
        _write_fake_media(pct_media, duration=4.0, subtitle="1\n00:00:00,000 --> 00:00:01,000\nOk.\n", extra_pad="pct")
        self.assertEqual(reccutlib.add_recording(
            rid, pct_media, part_id="p-pct", now=self.t0, state_dir=pct_state, log_path=self.log,
            ffmpeg_bin=str(self.ffmpeg), ffprobe_bin=str(self.ffprobe),
        )["reason"], "first_look")
        r_pct = reccutlib.add_recording(
            rid, pct_media, part_id="p-pct", now=self.t0 + datetime.timedelta(seconds=reccutlib.WHOLE_WAIT_S),
            state_dir=pct_state, log_path=self.log, ffmpeg_bin=str(self.ffmpeg), ffprobe_bin=str(self.ffprobe),
        )
        self.assertEqual((r_pct["status"], r_pct["has_captions"]), ("cut", True))

        # Direct _cut_media with out_dir in a separate `%`-bearing folder also escapes `%` cleanly
        sep_stage = self.root / "sep-stage"
        sep_out = self.root / "50%out"
        sep_stage.mkdir()
        sep_out.mkdir()
        sep_link = sep_stage / "in.mp4"
        os.symlink(str(pct_media), str(sep_link))
        sep_chunks, sep_caps, _ = reccutlib._cut_media(sep_link, sep_out, 4.0, True, 1, 2, str(self.ffmpeg))
        self.assertEqual((len(sep_chunks), sep_caps), (2, True))

        # 3. Long cut with mid-cut growth and now=None stamps first_seen at post-cut observation time
        slow_f = self.root / "slow-grow.mp4"
        _write_fake_media(slow_f, duration=3.0, mutate_on_cut=slow_f, extra_pad="slow")
        clock_val = [datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.timezone.utc)]
        real_dt = datetime.datetime

        class _StepDatetime(real_dt):
            @classmethod
            def now(cls, tz=None):
                return clock_val[0] if tz is None else clock_val[0].astimezone(tz)

        real_cut_media = reccutlib._cut_media

        def _advancing_cut(*args, **kwargs):
            res = real_cut_media(*args, **kwargs)
            clock_val[0] = clock_val[0] + datetime.timedelta(seconds=605)
            return res

        with unittest.mock.patch.object(reccutlib.datetime, "datetime", _StepDatetime), \
             unittest.mock.patch.object(reccutlib, "_cut_media", side_effect=_advancing_cut):
            r_s1 = reccutlib.add_recording(
                rid, slow_f, part_id="p-slow", now=None, state_dir=self.state, log_path=self.log,
                ffmpeg_bin=str(self.ffmpeg), ffprobe_bin=str(self.ffprobe),
            )
            self.assertEqual((r_s1["status"], r_s1["reason"]), ("wait", "first_look"))
            clock_val[0] = datetime.datetime(2026, 12, 30, 12, 10, 0, tzinfo=datetime.timezone.utc)
            r_s2 = reccutlib.add_recording(
                rid, slow_f, part_id="p-slow", now=None, state_dir=self.state, log_path=self.log,
                ffmpeg_bin=str(self.ffmpeg), ffprobe_bin=str(self.ffprobe),
            )
            self.assertEqual((r_s2["status"], r_s2["reason"], r_s2.get("wait_s")), ("wait", "growing", 600))
            pend_slow = self._row(rid)["pending_looks"][reccutlib.part_key_for("p-slow")]
            self.assertEqual(pend_slow["first_seen"], "2026-12-30T12:20:05Z")
            clock_val[0] = datetime.datetime(2026, 12, 30, 12, 20, 6, tzinfo=datetime.timezone.utc)
            r_s3 = reccutlib.add_recording(
                rid, slow_f, part_id="p-slow", now=None, state_dir=self.state, log_path=self.log,
                ffmpeg_bin=str(self.ffmpeg), ffprobe_bin=str(self.ffprobe),
            )
            self.assertEqual((r_s3["status"], r_s3["reason"], r_s3.get("wait_s")), ("wait", "settling", 599))

        # 4. Non-FileNotFoundError OSError launching ffprobe or ffmpeg wraps into CutError (never raw OSError)
        bad_bin = self.root / "bad-exec-bin"
        bad_bin.write_bytes(b"\x00\x01\x02not-elf")
        bad_bin.chmod(0o755)
        exec_f = self.root / "exec-err.mp4"
        _write_fake_media(exec_f, duration=3.0, extra_pad="exec-err")
        self.assertEqual(self._add(rid, exec_f, part_id="p-ex1", now=self.t0)["reason"], "first_look")
        with self.assertRaises(reccutlib.CutError) as ctx_p:
            reccutlib.add_recording(
                rid, exec_f, part_id="p-ex1", now=self.t0 + datetime.timedelta(seconds=600),
                state_dir=self.state, log_path=self.log, ffprobe_bin=str(bad_bin), ffmpeg_bin=str(self.ffmpeg),
            )
        self.assertIn("ffprobe failed to start:", str(ctx_p.exception))
        self.assertNotIn(str(bad_bin), str(ctx_p.exception))
        with self.assertRaises(reccutlib.CutError) as ctx_f:
            reccutlib.add_recording(
                rid, exec_f, part_id="p-ex1", now=self.t0 + datetime.timedelta(seconds=600),
                state_dir=self.state, log_path=self.log, ffprobe_bin=str(self.ffprobe), ffmpeg_bin=str(bad_bin),
            )
        self.assertIn("ffmpeg failed to start:", str(ctx_f.exception))
        self.assertNotIn(str(bad_bin), str(ctx_f.exception))

    def test_part_identity_replaced_bytes_and_leftover_versions(self):
        rid = "rec-f4f4f4f4f4f4f4f4"
        self._seed_row(rid, owner="own")
        wdir = reccutlib.work_dir(self.state, rid)
        hour = datetime.timedelta(hours=1)

        # 1. Another recording saved under a used path is refused, and the first part keeps its sound
        same = self.root / "Quartz Lantern Recording.mp4"
        _write_fake_media(same, duration=4.0, extra_pad="one")
        first = self._cut_whole(rid, same)
        key = first["part_id"]
        one = same.read_bytes()
        _write_fake_media(same, duration=6.0, extra_pad="two-longer")
        with self.assertRaises(reccutlib.CutRefused) as ctx:
            self._cut_whole(rid, same, t_start=self.t0 + hour)
        self.assertIn(f"--part-id {key} to replace it", str(ctx.exception))
        self.assertNotIn("Quartz", str(ctx.exception))
        self.assertTrue((wdir / "parts" / key / "v1" / "chunk-0000.wav").is_file())
        self.assertEqual([p["duration_s"] for p in self._row(rid)["parts"]], [4.0])

        # 2. The printed id is taken back as it stands: a new version, said on the line, with no second wait
        stale = wdir / "parts" / key / "v0"
        stale.mkdir()
        (stale / "chunk-0000.wav").write_bytes(b"left by a killed run")
        v2 = self._add(rid, same, now=self.t0 + 2 * hour, part_id=key)
        self.assertEqual((v2["status"], v2["part_id"], v2["version"], v2["parts_total"]), ("cut", key, 2, 1))
        self.assertIn("v2  replaces=v1", reccutlib.format_add(v2))
        self.assertEqual([d.name for d in (wdir / "parts" / key).iterdir()], ["v2"])
        # an id of that form which this meeting never printed is hashed like any other
        self.assertNotEqual(reccutlib._part_key_in_row({}, "p-" + "0" * 16, "/x"), "p-" + "0" * 16)

        # 3. Replaced bytes are told apart from a stored duplicate, and come back only on --add-replaced
        back = self.root / "back.mp4"
        back.write_bytes(one)
        r_old = self._cut_whole(rid, back, t_start=self.t0 + 3 * hour)
        self.assertEqual((r_old["status"], r_old["replaced"], r_old["version"]), ("duplicate", True, 2))
        self.assertIn("--add-replaced", reccutlib.format_add(r_old))
        r_add = self._add(rid, back, now=self.t0 + 4 * hour, add_replaced=True)
        self.assertEqual((r_add["status"], r_add["version"], r_add["parts_total"]), ("cut", 1, 2))
        r_now = self._add(rid, back, now=self.t0 + 5 * hour)
        self.assertEqual((r_now["status"], r_now["replaced"]), ("duplicate", False))

        # 4. A touched file and a copy answer duplicate at every look after the first two
        os.utime(back, ns=(1, 1))
        copy = self.root / "copy.mp4"
        copy.write_bytes(one)
        for path in (back, copy):
            got = [self._add(rid, path, now=self.t0 + (6 + n) * hour) for n in range(4)]
            self.assertEqual([g.get("reason") or g["status"] for g in got], ["first_look"] + ["duplicate"] * 3)

    def test_short_sound_broken_tools_and_unreadable_captions(self):
        rid = "rec-f5f5f5f5f5f5f5f5"
        self._seed_row(rid, owner="own")
        when = self.t0 + datetime.timedelta(seconds=1200)

        # 1. ffmpeg's own word for missing bytes, or sound well short of the index, waits with the looks kept
        for n, more in enumerate(({"cut_says": "stream 0, offset 0x1: partial file\n"},
                                  {"cut_says": "File ended prematurely at pos. 9\n"},
                                  {"audio_s": 60.0})):
            path = self.root / f"short-{n}.mp4"
            _write_fake_media(path, duration=60.0, chunk_durations=[20.0], extra_pad=str(n), **more)
            got = self._cut_whole(rid, path, part_id=f"short-{n}")
            self.assertEqual((got["status"], got["reason"]), ("wait", "incomplete"))
            self.assertEqual(self._add(rid, path, part_id=f"short-{n}", now=when)["reason"], "incomplete")
        self.assertNotIn("parts", self._row(rid))
        # video that outlasts whole sound is no missing sound
        longer = self.root / "longer.mp4"
        _write_fake_media(longer, duration=60.0, chunk_durations=[20.0], audio_s=20.0)
        self.assertEqual(self._cut_whole(rid, longer, part_id="longer")["status"], "cut")

        # 2. No sound track and an ffprobe that died are said as such, never as a missing index
        mute = self.root / "mute.mp4"
        _write_fake_media(mute, duration=3.0, has_audio=False)
        with self.assertRaisesRegex(reccutlib.CutRefused, "no sound track"):
            self._cut_whole(rid, mute, part_id="mute")
        dead = self.root / "dead.mp4"
        _write_fake_media(dead, duration=3.0, probe_signal=int(signal.SIGUSR1))
        with self.assertRaisesRegex(reccutlib.CutError, "stopped by a signal"):
            self._cut_whole(rid, dead, part_id="dead")

        # 3. Captions ffmpeg cannot read never cost the sound
        subs = self.root / "subs.mp4"
        _write_fake_media(subs, duration=3.0, subtitle="half", subtitle_codec="ttml", sub_fail=True)
        got = self._cut_whole(rid, subs, part_id="subs")
        self.assertEqual((got["status"], got["has_captions"], got["captions_error"]), ("cut", False, True))
        self.assertIn("captions=unreadable", reccutlib.format_add(got))
        self.assertEqual(list((reccutlib.work_dir(self.state, rid) / "parts").glob("*/v1/captions.srt")), [])

    def test_real_ffmpeg_timeline_truncation_and_title(self):
        """Late sound, a gap, a cut-off file and a titled one, on real FFmpeg; printed skip elsewhere."""
        ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        if not (ffmpeg and ffprobe):
            print("  skipped: real ffmpeg timeline case (ffmpeg/ffprobe not installed)", flush=True)
            self.skipTest("ffmpeg/ffprobe not installed")
        rid = "rec-f6f6f6f6f6f6f6f6"
        self._seed_row(rid, owner="own")
        tone = ["-f", "lavfi", "-i", "sine=frequency=300:duration=20"]

        def _make(name, *args):
            out = self.root / name
            r = subprocess.run([ffmpeg, "-nostdin", "-loglevel", "error", "-y", *args, str(out)],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            return out

        def _cut(path):
            return self._cut_whole(rid, path, part_id=path.name, chunk_seconds=10, ffmpeg_bin=ffmpeg, ffprobe_bin=ffprobe)

        def _part(path):
            return next(p for p in self._row(rid)["parts"] if p["part_id"] == reccutlib.part_key_for(path.name))

        late = _make("late.mp4", "-f", "lavfi", "-i", "color=size=16x16:rate=5:duration=28", "-itsoffset", "8", *tone,
                     "-map", "0:v", "-map", "1:a", "-c:v", "mpeg4", "-c:a", "aac")
        gap = _make("gap.mkv", *tone, "-af", "aselect='lt(t,5)+gt(t,15)'", "-c:a", "aac")
        # a file whose own clock starts late is whole too: ffmpeg cuts it from its first moment
        shifted = _make("shifted.ts", *tone, "-c:a", "aac", "-output_ts_offset", "30")
        for path, end in ((late, 28.0), (gap, 20.0), (shifted, 20.0)):
            self.assertEqual(_cut(path)["status"], "cut")
            self.assertAlmostEqual(_part(path)["chunks"][-1]["end_s"], end, delta=0.3)

        for name, args in (("whole.mp4", ["-movflags", "+faststart"]), ("whole.mkv", [])):
            data = _make(name, *tone, "-c:a", "aac", *args).read_bytes()
            short = self.root / ("short-" + name)
            short.write_bytes(data[:len(data) * 2 // 5])
            got = _cut(short)
            self.assertEqual((got["status"], got.get("reason")), ("wait", "incomplete"), name)

        titled = _make("titled.m4a", *tone, "-c:a", "aac", "-metadata", "title=Quartz Lantern Tag")
        self.assertEqual(_cut(titled)["status"], "cut")
        for ch in _part(titled)["chunks"]:
            self.assertNotIn(b"Quartz", (reccutlib.work_dir(self.state, rid) / ch["file"]).read_bytes())

    def test_real_ffmpeg_subtitle_track_and_no_captions(self):
        """Real MP4 subtitle track and no-caption cut where FFmpeg is installed; printed skip elsewhere."""
        real_ffmpeg = shutil.which("ffmpeg")
        real_ffprobe = shutil.which("ffprobe")
        if not (real_ffmpeg and real_ffprobe):
            print("  skipped: real ffmpeg subtitle track case (ffmpeg/ffprobe not installed)", flush=True)
            self.skipTest("ffmpeg/ffprobe not installed")

        rid = "rec-dddddddddddddddd"
        self._seed_row(rid, owner="own")
        srt_src = self.root / "caps.srt"
        srt_src.write_text(
            "1\n00:00:00,500 --> 00:00:02,000\nSpeaker One: I will send the revised plan.\n\n"
            "2\n00:00:02,500 --> 00:00:03,800\nSpeaker Two: Thank you.\n",
            encoding="utf-8",
        )
        mp4_with_sub = self.root / "Quartz Lantern Real 1234.mp4"
        r_build = subprocess.run(
            [
                real_ffmpeg, "-nostdin", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                "-i", str(srt_src),
                "-t", "4", "-c:a", "aac", "-c:s", "mov_text",
                str(mp4_with_sub),
            ],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(r_build.returncode, 0, r_build.stderr)

        r1 = reccutlib.add_recording(
            rid, mp4_with_sub, part_id="real-sub", chunk_seconds=2,
            now=self.t0, state_dir=self.state, log_path=self.log,
            ffmpeg_bin=real_ffmpeg, ffprobe_bin=real_ffprobe,
        )
        self.assertEqual((r1["status"], r1["reason"]), ("wait", "first_look"))
        r2 = reccutlib.add_recording(
            rid, mp4_with_sub, part_id="real-sub", chunk_seconds=2,
            now=self.t0 + datetime.timedelta(seconds=reccutlib.WHOLE_WAIT_S),
            state_dir=self.state, log_path=self.log,
            ffmpeg_bin=real_ffmpeg, ffprobe_bin=real_ffprobe,
        )
        self.assertEqual((r2["status"], r2["has_captions"]), ("cut", True))
        self.assertGreaterEqual(r2["chunks"], 2)
        wdir = reccutlib.work_dir(self.state, rid)
        row = self._row(rid)
        part = row["parts"][0]
        for ch in part["chunks"]:
            with wave.open(str(wdir / ch["file"]), "rb") as wf:
                self.assertEqual((wf.getnchannels(), wf.getsampwidth(), wf.getframerate()), (1, 2, 16000))
                self.assertGreater(wf.getnframes(), 0)
        cap_text = (wdir / part["captions_file"]).read_text(encoding="utf-8")
        self.assertIn("I will send the revised plan.", cap_text)
        self.assertNotIn("Quartz Lantern", json.dumps(row) + self.log.read_text(encoding="utf-8"))

        # Real MP4 with no caption stream goes on without captions
        mp4_no_sub = self.root / "plain.mp4"
        r_build2 = subprocess.run(
            [
                real_ffmpeg, "-nostdin", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                "-t", "2", "-c:a", "aac", str(mp4_no_sub),
            ],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(r_build2.returncode, 0, r_build2.stderr)
        reccutlib.add_recording(
            rid, mp4_no_sub, part_id="real-nosub",
            now=self.t0, state_dir=self.state, log_path=self.log,
            ffmpeg_bin=real_ffmpeg, ffprobe_bin=real_ffprobe,
        )
        r_ns = reccutlib.add_recording(
            rid, mp4_no_sub, part_id="real-nosub",
            now=self.t0 + datetime.timedelta(seconds=reccutlib.WHOLE_WAIT_S),
            state_dir=self.state, log_path=self.log,
            ffmpeg_bin=real_ffmpeg, ffprobe_bin=real_ffprobe,
        )
        self.assertEqual((r_ns["status"], r_ns["has_captions"]), ("cut", False))

        # Truncated/indexless file waits with no_index
        bad_mp4 = self.root / "truncated.mp4"
        bad_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 4096)
        reccutlib.add_recording(
            rid, bad_mp4, part_id="real-bad",
            now=self.t0, state_dir=self.state, log_path=self.log,
            ffmpeg_bin=real_ffmpeg, ffprobe_bin=real_ffprobe,
        )
        r_bad = reccutlib.add_recording(
            rid, bad_mp4, part_id="real-bad",
            now=self.t0 + datetime.timedelta(seconds=reccutlib.WHOLE_WAIT_S),
            state_dir=self.state, log_path=self.log,
            ffmpeg_bin=real_ffmpeg, ffprobe_bin=real_ffprobe,
        )
        self.assertEqual((r_bad["status"], r_bad["reason"]), ("wait", "no_index"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
