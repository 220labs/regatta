#!/usr/bin/env python3
"""Portable cases for `lib/recordingslib.py` and `navigate recordings plan|whose` (S1).

Uses scratch directories and a loopback stub Google Calendar/OAuth server (any OS, no network).
"""
import contextlib
import datetime
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import unittest.mock
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SEXTANT = Path(__file__).resolve().parents[1]
# public-deps: optional — navigate is held off the public copy until its publish review
NAVIGATE = SEXTANT / "bin" / "navigate"

sys.path.insert(0, str(SEXTANT / "lib"))
import find_core  # noqa: E402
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

            def _record(self, method, path, query):
                with outer._lock:
                    outer.requests.append({"method": method, "path": path, "query": query})

            def do_POST(self):
                u = urllib.parse.urlsplit(self.path)
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n).decode("utf-8") if n else ""
                form = {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}
                self._record("POST", u.path, {})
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


class RecordingsUnitTests(unittest.TestCase):
    """Portable direct tests of `lib/recordingslib.py` (runs with or without bin/navigate)."""

    @classmethod
    def setUpClass(cls):
        cls._suite_td = tempfile.TemporaryDirectory()
        suite_root = Path(cls._suite_td.name)
        cls._saved_env = {k: os.environ.get(k) for k in ("REGATTA_CONFIG", "HOME")}
        scratch_cfg = suite_root / "suite-cfg"
        scratch_cfg.mkdir(parents=True, exist_ok=True)
        os.environ["REGATTA_CONFIG"] = str(scratch_cfg)
        os.environ["HOME"] = str(suite_root / "suite-u")
        find_core.require()
        import common as core_common
        cls._saved_common_cfg = core_common.CONFIG
        core_common.CONFIG = scratch_cfg
        cls.common = core_common

    @classmethod
    def tearDownClass(cls):
        cls.common.CONFIG = cls._saved_common_cfg
        for k, v in cls._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cls._suite_td.cleanup()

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
