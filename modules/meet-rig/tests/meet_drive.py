#!/usr/bin/env python3
"""meet-rig's Drive calls against a stand-in over HTTP byte streams, with no socket or Google login."""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from http.client import HTTPResponse
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

T = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else Path(tempfile.gettempdir()).resolve()
MOD = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MOD / "lib"))
import meetlib  # noqa: E402  suite path setup for meet-rig lib

AT = "@"
ME, HOST, PEER = (f"acct-{n}{AT}example.com" for n in ("me", "host", "peer"))
WORD, KEY = "tok0", "0-rkeyAb_1"
VIDEO, DOC = "video/mp4", "application/vnd.google-apps.document"
FOLDER, SHORTCUT = "application/vnd.google-apps.folder", "application/vnd.google-apps.shortcut"
BYTES, TEXT = b"\x00\x01recording" * 9000, b"Suggested next steps\n* Sam Lee will reply.\n"
CANARY = "Qzcanary"


class Wire:
    """The handler and HTTPResponse's socket-shaped byte streams; no listener is needed."""

    def __init__(self, raw: bytes) -> None:
        self.raw, self.output = raw, io.BytesIO()

    def makefile(self, *_args: Any) -> io.BytesIO:
        return io.BytesIO(self.raw)

    def sendall(self, data: bytes) -> None:
        self.output.write(data)


class Drive:
    """Files by id. `meet` False: Meet did not make it, so the scope shows it nowhere. `link`: opened by its key alone."""

    def __init__(self) -> None:
        self.reset()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                url = urllib.parse.urlsplit(self.path)
                query = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
                keys = dict(pair.split("/", 1) for pair in (self.headers.get("X-Goog-Drive-Resource-Keys") or "").split(",") if pair)
                outer.log.append((url.path, query, keys))
                status, body = outer.answer(url.path, query, keys, self.headers.get("Authorization") or "")
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_a: object) -> None:
                return

        self.handler = Handler

    def open(self, request: urllib.request.Request, **_kwargs: Any) -> HTTPResponse:
        """Run the real handler and response parser on the client's request, in memory."""
        if (request.type, request.host) != ("http", "127.0.0.1"):
            raise AssertionError("the stand-in accepts this host's Drive endpoint alone")
        raw = f"{request.get_method()} {request.selector} HTTP/1.0\r\n"
        raw += "".join(f"{name}: {value}\r\n" for name, value in request.header_items()) + "\r\n"
        wire = Wire(raw.encode("ascii") + (request.data or b""))
        self.handler(wire, ("127.0.0.1", 0), None)
        response = HTTPResponse(Wire(wire.output.getvalue()))
        response.begin()
        if response.status >= 400:
            raise urllib.error.HTTPError(request.full_url, response.status, response.reason, response.headers, response)
        return response

    def reset(self) -> None:
        self.log: list[tuple[str, dict[str, str], dict[str, str]]] = []
        self.files: dict[str, dict[str, Any]] = {}
        self.scoped, self.bytes, self.page, self.broken_page, self.partial = True, BYTES, 2, 0, False
        self.barred: dict[str, tuple[int, str]] = {}   # a file id → the refusal its bytes meet

    def add(self, fid: str, name: str, *, mime: str = VIDEO, owner: str = HOST, shared: str = "", **more: Any) -> str:
        row = {"id": fid, "name": name, "mimeType": mime, "createdTime": "2026-12-28T20:00:00.000Z",
               "modifiedTime": "2026-12-28T20:05:00.000Z", "meet": True, "link": "", **more}
        if not row.get("driveId"):   # Google fills no owner in a shared drive
            row["owners"] = [{"emailAddress": owner, "displayName": CANARY}]
        if mime == VIDEO:
            row.update({"size": str(len(BYTES)), "md5Checksum": hashlib.md5(BYTES).hexdigest(), **more})
        if shared:
            row["sharedWithMeTime"] = shared
        self.files[fid] = row
        return fid

    @staticmethod
    def no(status: int, reason: str) -> tuple[int, dict[str, Any]]:
        return status, {"error": {"code": status, "message": f"{CANARY} {reason}", "errors": [{"reason": reason, "message": f"{CANARY} {reason}"}]}}

    @staticmethod
    def shown(row: dict[str, Any], fields: str) -> dict[str, Any]:
        """The asked fields alone, as Drive answers."""
        out: dict[str, Any] = {}
        for name, _, inner in re.findall(r"(\w+)(\(([^()]*)\))?", fields):
            if name in ("meet", "link") or row.get(name) is None:
                continue
            pick, held = inner.split(","), row[name]
            if inner and isinstance(held, list):
                out[name] = [{k: v for k, v in part.items() if k in pick} for part in held]
            else:
                out[name] = {k: v for k, v in held.items() if k in pick} if inner else held
        return out

    def answer(self, path: str, q: dict[str, str], keys: dict[str, str], auth: str) -> tuple[int, Any]:
        if auth != f"Bearer {WORD}":
            return self.no(401, "authError")
        if not self.scoped or not path.startswith("/files"):   # drives.get takes no Meet-files scope
            return self.no(403, "insufficientPermissions")
        if path == "/files":
            return self.listing(q)
        fid = path.split("/")[2]
        row = self.files.get(fid)
        if not row or not row["meet"] or (row["link"] and keys.get(fid) != row["link"]):
            return self.no(404, "notFound")
        if path.endswith("/export"):
            return (200, TEXT) if row["mimeType"] == DOC and q["mimeType"] == "text/plain" else self.no(403, "fileNotExportable")
        if q.get("alt") == "media":
            return self.no(*self.barred[fid]) if fid in self.barred else (200, self.bytes)
        return 200, self.shown(row, q["fields"])

    def listing(self, q: dict[str, str]) -> tuple[int, Any]:
        mine = q["q"].startswith("'me' in owners and ")
        wanted = q["q"].endswith(f" and trashed = false and mimeType != '{FOLDER}'") or q["q"].endswith(f"trashed = false and mimeType != '{FOLDER}'")
        if not wanted or not (mine or q["q"].startswith("sharedWithMe and ")) or q.get("includeItemsFromAllDrives") != "true" \
                or q.get("supportsAllDrives") != "true":
            return self.no(400, "invalid")
        rows = [r for r in self.files.values() if r["meet"] and not r["link"] and not r.get("trashed") and r["mimeType"] != FOLDER
                and ((r.get("owners") or [{}])[0].get("emailAddress") == ME if mine else bool(r.get("sharedWithMeTime")))]
        at = int(q.get("pageToken") or 0)
        if self.broken_page and at // self.page + 1 == self.broken_page:
            return self.no(403, "userRateLimitExceeded")
        more = {"nextPageToken": str(at + self.page)} if at + self.page < len(rows) else {}
        fields = q["fields"].split("files(", 1)[1][:-1]
        return 200, {"files": [self.shown(r, fields) for r in rows[at:at + self.page]], "incompleteSearch": self.partial, **more}


DRIVE = Drive()
meetlib.DRIVE_API = "http://127.0.0.1"


def setUpModule() -> None:
    transport = mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=DRIVE.open)
    transport.start()
    unittest.addModuleCleanup(transport.stop)


class Case(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        DRIVE.reset()
        box = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(box.cleanup)
        self.into = Path(box.name) / "meeting"
        self.into.mkdir()

    def refused(self, why: str, call: Any, *args: Any, **kwargs: Any) -> None:
        with self.assertRaises(meetlib.Refused) as caught:
            call(*args, **kwargs)
        self.assertEqual((caught.exception.why, caught.exception.code), (why, 2), str(caught.exception))
        for word in (WORD, KEY, CANARY, AT):   # nor Google's own words, which may name the file
            self.assertNotIn(word, str(caught.exception))
        self.assertEqual(sorted(p.name for p in self.into.parent.rglob("*")), ["meeting"])

    def paths(self) -> list[str]:
        return [path for path, _, _ in DRIVE.log]


class Look(Case):
    def test_another_accounts_recording(self) -> None:
        DRIVE.add("recShared001", f"{CANARY} - 2026/12/28 10:00 PST - Recording", shared="2026-12-28T21:00:00.000Z",
                  sharingUser={"emailAddress": PEER}, videoMediaMetadata={"durationMillis": "1500500", "width": 1})
        self.assertEqual(meetlib.look(lambda: WORD, "recShared001"), {
            "platform": "meet", "kind": "recording", "id": "recShared001", "key": "", "name": f"{CANARY} - 2026/12/28 10:00 PST - Recording",
            "size": len(BYTES), "checksum": hashlib.md5(BYTES).hexdigest(), "changed": "2026-12-28T20:05:00.000Z", "length": 1500.5,
            "owner": HOST, "sharer": PEER, "shared": "2026-12-28T21:00:00.000Z", "code": "", "start": "2026-12-28T18:00:00Z"})

    def test_what_drive_does_not_say_is_empty(self) -> None:
        DRIVE.add("recBare00001", "Renamed", owner=ME, size=None, md5Checksum=None)
        row = meetlib.look(WORD, "recBare00001")
        self.assertEqual([row[k] for k in ("size", "checksum", "length", "sharer", "code", "start")], [None, "", None, "", "", ""])
        self.assertEqual((row["owner"], row["shared"]), (ME, "2026-12-28T20:00:00.000Z"))
        self.refused("unfinished", meetlib.fetch, WORD, "recBare00001", self.into)

    def test_a_document_is_notes_or_a_transcript(self) -> None:
        for name, kind in (("Weekly - 2026/12/28 10:00 PST - Notes by Gemini", "notes"), ("Weekly - 2026/12/28 10:00 PST - Transcript", "transcript"),
                           ("Transcript review - 2026/12/28 10:00 PST - Notes by Gemini", "notes"),
                           ("Weekly - 2026/12/28 10:00 PST - Transcript (1)", "transcript"), ("Weekly transcript", "transcript"),
                           ("Weekly - Transkript", ""), ("Plan", "")):
            DRIVE.add("docNotes0001", name, mime=DOC)
            self.assertEqual(meetlib.look(WORD, "docNotes0001")["kind"], kind)

    def test_code_and_start_where_the_name_gives_them(self) -> None:
        for name, code, start in (
            ("abc-defg-hij (2026-12-28 10:00 GMT-8)", "abc-defg-hij", "2026-12-28T18:00:00Z"),
            ("abc-defg-hij - 2026/12/28 10:00 PST - Recording", "abc-defg-hij", "2026-12-28T18:00:00Z"),
            ("Plan 2025/01/02 09:00 UTC - 2026/12/28 01:00 GMT+5:30 - Recording", "", "2026-12-27T19:30:00Z"),
            ("Release 2026-12-28 09:00 - 2026/12/28 10:00 PST - Recording", "", "2026-12-28T18:00:00Z"),
            ("our-team-day sync - 2026/07/28 10:00 PDT - Recording", "", "2026-07-28T17:00:00Z"),
            ("Incident 2026-12-20 10:00 review (2026-12-28 10:00 GMT-8)", "", "2026-12-28T18:00:00Z"),
            ("Incident 2026-12-20 10:00 UTC", "", ""), ("Incident 2026-12-20 10:00 UTC - 2026/12/28 - Recording", "", ""),
            ("Incident 2026-12-20 10:00 UTC - 2026/12/28 9:00 PST - Recording", "", ""),
            ("Incident - 2026-12-20 10:00 UTC - 2026/12/28 9:00 PST - Recording", "", ""),
            ("Incident - 2026/12/20 10:00 UTC - 2026/1/5 10:00 PST - Recording", "", ""),
            ("Incident - 2026/12/20 10:00 UTC - 28.12.2026 10:00 - Recording", "", ""),
            ("Incident - 2026/12/20 10:00 UTC - Dec 28, 2026 - Recording", "", ""),
            ("Incident (2026-12-20 10:00 UTC) - 28 Dec 2026 - Recording", "", ""), ("Plan (2026-12-20 10:00 UTC) notes", "", ""),
            ("Weekly - 2026/12/28 10:00 PST - Transcript (1)", "", "2026-12-28T18:00:00Z"),
            ("abc-defg-hij (2026-12-28 10:00 GMT-8) (1)", "abc-defg-hij", "2026-12-28T18:00:00Z"),
            ("Weekly - 2026/12/28 10:00 IST - Recording", "", ""),   # India's or Ireland's: no guess
            ("Weekly - 2026/12/28 10:00 AM PST - Recording", "", ""), ("Weekly - 2026/13/28 10:00 PST - Recording", "", ""),
            ("Weekly - 2026/12/28 - Recording", "", ""),
            ("Weekly - 2026/12/28 10:00 GMT\u22128 - Recording", "", "2026-12-28T18:00:00Z"),
            ("Weekly - 2026/12/28 10:00 GMT+0530 - Recording", "", "2026-12-28T04:30:00Z"),
            ("abc-defg-hij (2026-12-28 10:00 GMT -8)", "abc-defg-hij", ""),   # an offset it cannot read is not GMT
            *((f"Weekly - 2026/12/28 10:00 {zone} - Recording", "", "") for zone in ("GMT+5.5", "GMT+99", "GMT+5:99", "GMT+123", "PST-8")),
        ):
            with self.subTest(name=name):
                DRIVE.add("recNamed0001", name)
                row = meetlib.look(WORD, "recNamed0001")
                self.assertEqual((row["code"], row["start"]), (code, start))

    def test_a_shortcut_is_followed_to_the_file(self) -> None:
        DRIVE.add("recTarget001", "Weekly", link=KEY)
        DRIVE.add("cutTarget001", "Weekly", mime=SHORTCUT, owner=ME, createdTime="2026-12-28T22:00:00.000Z",
                  shortcutDetails={"targetId": "recTarget001", "targetResourceKey": KEY, "targetMimeType": VIDEO})
        row = meetlib.look(WORD, "cutTarget001")
        self.assertEqual((row["id"], row["key"], row["owner"], row["shared"]), ("recTarget001", KEY, HOST, "2026-12-28T22:00:00.000Z"))
        self.assertEqual(meetlib.fetch(WORD, row["id"], self.into, row["key"]).read_bytes(), BYTES)

    def test_what_is_refused(self) -> None:
        DRIVE.add("dirMeet00001", "Google Meet", mime=FOLDER, owner=ME)
        DRIVE.add("sheetMeet001", "Attendance", mime="application/vnd.google-apps.spreadsheet")
        DRIVE.add("recOther0001", "Holiday.mp4", meet=False)
        for n, target in enumerate(("dirMeet00001", "goneFile0001", "../../drives", "cutLoop00003")):
            DRIVE.add(f"cutLoop0000{n}", "x", mime=SHORTCUT, shortcutDetails={"targetId": target})
        DRIVE.add("recTrash0001", "Weekly", trashed=True)
        DRIVE.add("cutTrash0001", "Weekly", mime=SHORTCUT, owner=ME, shortcutDetails={"targetId": "recTrash0001"})
        for fid, why in (("recTrash0001", "trashed"), ("cutTrash0001", "trashed"), ("dirMeet00001", "folder"), ("sheetMeet001", "not-meet"), ("recOther0001", "not-found"), ("cutLoop00000", "folder"),
                         ("cutLoop00001", "not-found"), ("cutLoop00002", "not-found"), ("cutLoop00003", "not-meet")):
            with self.subTest(fid=fid):
                self.refused(why, meetlib.look, WORD, fid)
                self.refused(why, meetlib.fetch, WORD, fid, self.into)

    def test_a_shared_drives_file_is_refused_before_its_drive_is_asked_for(self) -> None:
        DRIVE.add("recTeam00001", CANARY, driveId="drvTeam00001", parents=["drvTeam00001"])
        DRIVE.add("cutTeam00001", CANARY, mime=SHORTCUT, owner=ME, shortcutDetails={"targetId": "recTeam00001"})
        for fid in ("recTeam00001", "cutTeam00001"):
            self.refused("shared-drive", meetlib.look, WORD, fid)
            self.refused("shared-drive", meetlib.fetch, WORD, fid, self.into)
        self.assertEqual({p.split("/")[1] for p in self.paths()}, {"files"})

    def test_the_token(self) -> None:
        DRIVE.add("recToken0001", "Weekly")
        for empty in (None, "", " ", lambda: None):
            self.refused("login", meetlib.look, empty, "recToken0001")
        self.assertEqual(DRIVE.log, [])
        self.refused("login", meetlib.look, "tokold", "recToken0001")
        DRIVE.scoped = False
        self.refused("scope", meetlib.look, WORD, "recToken0001")
        self.refused("scope", meetlib.fetch, WORD, "recToken0001", self.into)
        self.refused("scope", meetlib.listed, WORD)

    def test_an_id_or_key_that_is_none_asks_nothing(self) -> None:
        for fid, key in (("../about", None), ("", None), (None, None), ("recKeyed0001", "a\r\nX: y"), ("recKeyed0001", "a,b/c")):
            self.refused("argument", meetlib.look, WORD, fid, key)
            self.refused("argument", meetlib.fetch, WORD, fid, self.into, key)
        self.assertEqual(DRIVE.log, [])

    def test_a_core_that_does_not_load_names_no_path(self) -> None:
        said = f"regatta core locator missing at /{CANARY}/find_core.py"
        with mock.patch.object(meetlib, "_DRIVE_LIB", []), mock.patch.object(meetlib, "load_core", lambda: (None, said)):
            self.refused("drive-rig", meetlib.look, WORD, "recToken0001")

    def test_a_drive_rig_that_does_not_fit_is_refused(self) -> None:
        core = meetlib.load_core()[0]
        lib = self.into.parent.parent / f"{self.into.parent.name}-older" / "lib"
        lib.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, lib.parent)
        stand_in = SimpleNamespace(module_path=lambda _name: str(lib.parent),   # a name of its own: a load runs into the module of that name
                                   load_source=lambda _name, path: core.load_source("meet_rig_older_drivelib", path))
        for text in ("import qz_no_such_module\n", "class Refused(Exception): pass\n", "def save(): pass\nclass Drive: pass\n", "(\n"):
            (lib / "drivelib.py").write_text(text, encoding="utf-8")
            with mock.patch.object(meetlib, "_DRIVE_LIB", []), mock.patch.object(meetlib, "load_core", lambda: (stand_in, "")):
                self.refused("drive-rig", meetlib.look, WORD, "recToken0001")


class Fetch(Case):
    def test_cleanup_failures_never_print_store_paths(self) -> None:
        DRIVE.add("recCleanup01", "Weekly")
        lib = meetlib._drive_lib()
        for mismatch in (False, True):
            with self.subTest(mismatch=mismatch):
                folder = self.into / f"{CANARY}-{mismatch}"
                folder.mkdir()
                DRIVE.bytes = BYTES[:-1] + b"x" if mismatch else BYTES
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err), \
                        mock.patch.object(lib.shutil, "rmtree", side_effect=PermissionError(13, "cleanup denied")):
                    if mismatch:
                        with self.assertRaises(meetlib.Refused) as caught:
                            meetlib.fetch(WORD, "recCleanup01", folder)
                        self.assertEqual(caught.exception.why, "mismatch")
                    else:
                        self.assertEqual(meetlib.fetch(WORD, "recCleanup01", folder).read_bytes(), BYTES)
                self.assertNotIn(CANARY, out.getvalue() + err.getvalue())
                self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
                self.assertEqual(len(list(folder.glob(".drive-rig.*"))), 1)
        DRIVE.bytes = BYTES
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(meetlib.fetch(WORD, "recCleanup01", self.into).read_bytes(), BYTES)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        self.assertEqual(list(self.into.glob(".drive-rig.*")), [])

    def test_drive_cli_still_names_cleanup_failures(self) -> None:
        DRIVE.add("recCleanup01", "Weekly")
        reader = meetlib._Reader(WORD)
        for mismatch in (False, True):
            with self.subTest(mismatch=mismatch):
                folder = self.into / str(mismatch)
                folder.mkdir()
                DRIVE.bytes = BYTES[:-1] + b"x" if mismatch else BYTES
                rig = SimpleNamespace(drive=reader.drive, wrote=False, scopes_of=lambda *_args: set(),
                                      pick=lambda _ref: (reader.record("recCleanup01", ""), ""))
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err), \
                        mock.patch.object(reader.lib.shutil, "rmtree", side_effect=PermissionError(13, "cleanup denied")):
                    if mismatch:
                        with self.assertRaises(reader.lib.Refused) as caught:
                            reader.lib.cmd_download(rig, "recCleanup01", str(folder / "recording.mp4"))
                        self.assertEqual(caught.exception.reason, "mismatch")
                    else:
                        self.assertEqual(reader.lib.cmd_download(rig, "recCleanup01", str(folder / "recording.mp4")), 0)
                self.assertEqual(rig.wrote, not mismatch)
                rest = list(folder.glob(".drive-rig.*"))
                self.assertEqual(len(rest), 1)
                self.assertIn(f"delete {rest[0]}", err.getvalue())
                self.assertEqual(bool(out.getvalue()), not mismatch)

    def test_a_link_only_file_needs_its_key_on_every_request(self) -> None:
        DRIVE.add("recLinked001", "Weekly", link=KEY)
        self.refused("not-found", meetlib.fetch, WORD, "recLinked001", self.into)
        DRIVE.log.clear()
        got = meetlib.fetch(WORD, "recLinked001", self.into, KEY)
        self.assertEqual([keys for _, _, keys in DRIVE.log], [{"recLinked001": KEY}] * 2)
        self.assertNotIn(KEY, json.dumps([q for _, q, _ in DRIVE.log]))   # in the header alone
        self.assertEqual((got.read_bytes(), got.stat().st_mode & 0o777), (BYTES, 0o600))

    def test_it_writes_one_file_named_by_its_id_into_the_folder_alone(self) -> None:
        DRIVE.add("recFetch0001", f"../{CANARY}.mp4")
        DRIVE.add("docFetch0001", CANARY, mime=DOC)
        self.assertEqual(meetlib.fetch(WORD, "recFetch0001", self.into), self.into / "recFetch0001.mp4")
        self.assertEqual(meetlib.fetch(WORD, "docFetch0001", str(self.into)).read_bytes(), TEXT)
        for into, why in ((self.into, "exists"), (self.into / "gone", "argument"), (self.into / "recFetch0001.mp4", "argument")):
            with self.assertRaises(meetlib.Refused) as caught:
                meetlib.fetch(WORD, "recFetch0001", into)
            self.assertEqual(caught.exception.why, why)
        self.assertEqual(sorted(p.name for p in self.into.parent.rglob("*")), ["docFetch0001.txt", "meeting", "recFetch0001.mp4"])

    def test_no_folder_given_is_not_the_current_one(self) -> None:
        DRIVE.add("recEmpty0001", "Weekly")
        for into in ("", " ", None, 5, Path(""), Path("."), "meeting"):
            self.refused("argument", meetlib.fetch, WORD, "recEmpty0001", into)
        self.assertEqual(DRIVE.log, [])

    def test_bytes_that_are_not_the_file_are_not_kept(self) -> None:
        DRIVE.add("recWrong0001", "Weekly")
        for wrong in (BYTES[:-1] + b"x", BYTES[:-9]):
            DRIVE.bytes = wrong
            self.refused("mismatch", meetlib.fetch, WORD, "recWrong0001", self.into)

    def test_a_refused_download_says_which(self) -> None:
        DRIVE.add("recBarred001", "Weekly")
        for status, reason, why in ((403, "cannotDownloadFile", "no-download"), (403, "cannotExportFile", "no-download"), (403, "userRateLimitExceeded", "drive"), (404, "notFound", "not-found")):
            DRIVE.barred["recBarred001"] = (status, reason)
            self.refused(why, meetlib.fetch, WORD, "recBarred001", self.into)


class Listed(Case):
    def fill(self) -> None:
        DRIVE.add("recShared001", "Weekly", shared="2026-12-28T21:00:00.000Z", sharingUser={"emailAddress": PEER})
        DRIVE.add("cutShared001", "Weekly", mime=SHORTCUT, owner=ME, createdTime="2026-12-28T21:30:00.000Z", shortcutDetails={"targetId": "recShared001"})
        DRIVE.add("cutMeet00001", "Talk", mime=SHORTCUT, owner=ME, createdTime="2026-12-28T22:00:00.000Z", shortcutDetails={"targetId": "recCut000001"})
        DRIVE.add("recCut000001", "Talk")
        DRIVE.add("recOwn000001", "Mine", owner=ME, createdTime="2026-12-28T20:30:00.000Z")
        DRIVE.add("docOwn000001", "Mine - Notes by Gemini", mime=DOC, owner=ME, createdTime="2026-12-28T20:31:00.000Z")
        DRIVE.add("dirOwn000001", "Google Meet", mime=FOLDER, owner=ME)
        DRIVE.add("recOther0001", "Holiday.mp4", meet=False, shared="2026-12-28T21:00:00.000Z")

    def test_both_lists_whole_each_file_once(self) -> None:
        self.fill()
        rows = meetlib.listed(WORD)
        self.assertEqual([(r["id"], r["shared"][11:16]) for r in rows],
                         [("recOwn000001", "20:30"), ("docOwn000001", "20:31"), ("recShared001", "21:30"), ("recCut000001", "22:00")])
        self.assertEqual(rows.refused, {})
        self.assertEqual(dict(rows[2], shared=""), dict(meetlib.look(WORD, "recShared001"), shared=""))
        self.assertEqual([p for p in self.paths()].count("/files"), 3)   # one page of what was shared, two of its own

    def test_a_shortcuts_key_stays_whichever_came_first(self) -> None:
        DRIVE.add("recKeyed0001", "Weekly", shared="2026-12-28T21:30:00.000Z")
        for made in ("21:00", "22:00"):
            DRIVE.add("cutKeyed0001", "Weekly", mime=SHORTCUT, owner=ME, createdTime=f"2026-12-28T{made}:00.000Z",
                      shortcutDetails={"targetId": "recKeyed0001", "targetResourceKey": KEY})
            self.assertEqual([r["key"] for r in meetlib.listed(WORD)], [KEY])

    def test_since_is_an_instant_and_keeps_its_own_moment(self) -> None:
        self.fill()
        for since in ("2026-12-28T21:30:00Z", "2026-12-28T13:30:00.000-08:00", datetime(2026, 12, 28, 21, 30, tzinfo=timezone.utc)):
            self.assertEqual([r["id"] for r in meetlib.listed(WORD, since)], ["recShared001", "recCut000001"])
        self.assertEqual(meetlib.listed(WORD, "2026-12-28T22:00:00.001Z"), [])
        for bad in ("2026-12-28", "", 5, datetime(2026, 12, 28)):
            self.refused("argument", meetlib.listed, WORD, bad)

    def test_what_is_left_out_is_counted(self) -> None:
        DRIVE.add("recTeam00001", CANARY, driveId="drvTeam00001", shared="2026-12-28T21:00:00.000Z")
        DRIVE.add("recTeam00002", CANARY, driveId="drvTeam00001", shared="2026-12-20T21:00:00.000Z")
        DRIVE.add("sheetMeet001", CANARY, mime="application/vnd.google-apps.spreadsheet", shared="2026-12-28T21:00:00.000Z")
        DRIVE.add("cutGone00001", CANARY, mime=SHORTCUT, owner=ME, shortcutDetails={"targetId": "goneFile0001"})
        DRIVE.add("recTrash0001", CANARY, trashed=True)
        DRIVE.add("cutTrash0001", CANARY, mime=SHORTCUT, owner=ME, shortcutDetails={"targetId": "recTrash0001"})
        rows = meetlib.listed(WORD, "2026-12-27T00:00:00Z")
        self.assertEqual((list(rows), rows.refused), ([], {"shared-drive": 1, "not-meet": 1, "not-found": 1, "trashed": 1}))
        self.assertEqual({p.split("/")[1] for p in self.paths()}, {"files"})

    def test_a_file_left_out_counts_once_however_many_point_at_it(self) -> None:
        DRIVE.add("recTeam00001", CANARY, driveId="drvTeam00001", shared="2026-12-28T21:00:00.000Z")
        for n in range(2):
            DRIVE.add(f"cutTeam0000{n}", CANARY, mime=SHORTCUT, owner=ME, shortcutDetails={"targetId": "recTeam00001"})
        rows = meetlib.listed(WORD)
        self.assertEqual((list(rows), rows.refused), ([], {"shared-drive": 1}))

    def test_a_list_cut_at_a_page_is_no_list(self) -> None:
        for n in range(5):
            DRIVE.add(f"recPage0000{n}", "Weekly", shared=f"2026-12-28T21:0{n}:00.000Z")
        self.assertEqual(len(meetlib.listed(WORD)), 5)
        DRIVE.broken_page = 3
        self.refused("drive", meetlib.listed, WORD)
        DRIVE.broken_page, DRIVE.partial = 0, True
        self.refused("drive", meetlib.listed, WORD)


if __name__ == "__main__":
    unittest.main(verbosity=1)
