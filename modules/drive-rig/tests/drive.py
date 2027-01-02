#!/usr/bin/env python3
"""drive-rig against a stand-in Drive: each case runs the real command and reads the stand-in's own state after."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

T = Path(sys.argv.pop(1)).resolve()
MOD = Path(__file__).resolve().parent.parent
BIN = MOD / "bin" / "drive-rig"
sys.path.insert(0, str(MOD.parent / "regatta" / "hooks"))
import common  # noqa: E402

AT = "@"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"
OWNER, ANN, BOB, ED = (f"acct-{n}{AT}example.com" for n in ("owner", "ann", "bob", "ed"))
GHOST = f"nobody{AT}example.com"
BYTES = b"\x00\x01recording" * 200000
FOLDER = "application/vnd.google-apps.folder"
SHORTCUT = "application/vnd.google-apps.shortcut"
RANK = ["reader", "commenter", "writer", "fileOrganizer", "organizer", "owner"]


def perm(pid: str, who: str, role: str, **more: Any) -> dict[str, Any]:
    return {"id": pid, "type": "user", "role": role, "emailAddress": who,
            "permissionDetails": [{"inherited": False, "role": role}], **more}


class Stub:
    """Files, permissions and the faults a case sets."""

    def __init__(self) -> None:
        outer = self
        self.reset()

        class Handler(BaseHTTPRequestHandler):
            def send(self, status: int, body: object, kind: str = "application/json") -> None:
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(raw) + (90 if outer.cut and kind == "text/plain" else 0)))
                self.end_headers()
                if outer.stall and kind == "video/mp4":
                    self.wfile.write(raw[:1000])
                    outer.stall.wait(60)
                    return
                self.wfile.write(raw)

            def answer(self) -> None:
                url = urllib.parse.urlsplit(self.path)
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                outer.log.append((self.command, url.path))
                q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
                if url.path in ("/token", "/tokeninfo"):
                    self.send(*outer.oauth(url.path, {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}))
                    return
                if self.headers.get("Authorization") != "Bearer acc0" or outer.revoked:
                    self.send(401, {"error": {"message": "Invalid Credentials"}})
                    return
                got = outer.drive(self.command, url.path, q, json.loads(raw) if raw else {})
                if got is None:
                    self.close_connection = True   # the change was made, the answer never came
                    return
                self.send(*got)

            do_GET = do_POST = do_PATCH = do_DELETE = answer

            def log_message(self, *_a: object) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reset(self) -> None:
        self.log: list[tuple[str, str]] = []
        self.sent: list[tuple[dict[str, Any], dict[str, str]]] = []
        self.revoked = False
        self.refresh = "ok"
        self.gscope = DRIVE_SCOPE
        self.fault: dict[str, str] = {}   # address → what goes wrong with its change
        self.short = self.cut = False
        self.slow = threading.Event()   # a "slow" change is made at once and answered once it is set
        self.stall: threading.Event | None = None   # a file's bytes stop part way until it is set
        self.refuse: set[str] = set()   # the methods Drive refuses
        self.before: list[dict[str, Any]] = []
        self.terse = False   # a change is answered with its id alone
        self.stale = 0   # how many lists after a change still show the file as it was before
        self.deaf = False   # once something changed, who has the file does not read
        self.down = ""   # a file whose metadata meets a rate limit
        self.alias: dict[str, str] = {}   # an address → the one Drive lists the person by
        self.drives = {"drvData00001": "data", "drvOther0001": "Client drive"}
        self.files: dict[str, dict[str, Any]] = {}
        self.perms: dict[str, list[dict[str, Any]]] = {}
        self.add("fileMine0001", "Weekly call.mp4", None, "rootMine0001")
        self.files["rootMine0001"] = {"id": "rootMine0001", "name": "My Drive", "mimeType": FOLDER}
        for fid, name, up in (("dirOpen00001", "open-repo", "drvData00001"), ("dirSecret001", "client-repo", "drvData00001"),
                              ("dirVault0001", "_secrets", "drvData00001")):
            self.add(fid, name, "drvData00001", up, mimeType=FOLDER)
        self.add("fileOpen0001", "Open call.mp4", "drvData00001", "dirOpen00001")
        self.add("fileConf0001", "Hidden call.mp4", "drvData00001", "dirSecret001")
        self.add("fileKeys0001", "call.env", "drvData00001", "dirVault0001")
        self.add("fileDoc00001", "Call notes", None, "rootMine0001", mimeType="application/vnd.google-apps.document")
        self.add("fileSheet001", "Call sheet", None, "rootMine0001", mimeType="application/vnd.google-apps.spreadsheet")

    def add(self, fid: str, name: str, drive: str | None, parent: str, **more: Any) -> None:
        self.files[fid] = {"id": fid, "name": name, "mimeType": "video/mp4", "parents": [parent], "trashed": False,
                           "size": str(len(BYTES)), "md5Checksum": hashlib.md5(BYTES).hexdigest(), "modifiedTime": "2026-12-28T10:00:00Z",
                           "webViewLink": f"https://drive.google.com/file/d/{fid}/view", "capabilities": {"canShare": True}, **more}
        if drive:
            self.files[fid]["driveId"] = drive
        top = perm("p-owner", OWNER, "organizer" if drive else "owner")
        if drive:
            top["permissionDetails"] = [{"inherited": True, "role": "organizer"}]
        self.perms[fid] = [top]

    def oauth(self, path: str, form: dict[str, str]) -> tuple[int, dict[str, Any]]:
        if path == "/tokeninfo":
            return 200, {"scope": self.gscope, "email": OWNER}
        if form.get("grant_type") == "authorization_code":
            return 200, {"access_token": "acc0", "refresh_token": "ref1", "scope": DRIVE_SCOPE}
        return (200, {"access_token": "acc0"}) if self.refresh == "ok" else (400, {"error": "invalid_grant"})

    def drive(self, method: str, path: str, q: dict[str, str], body: dict[str, Any]) -> tuple[Any, ...] | None:
        parts = path.strip("/").split("/")
        everywhere = parts[0] == "files" and parts[-1] != "export"   # where Google documents the parameter
        if (q.get("supportsAllDrives") == "true") != everywhere:
            return 400, {"error": {"message": "supportsAllDrives"}}
        if parts == ["about"]:
            return 200, {"user": {"emailAddress": OWNER}}
        if parts[0] == "drives":
            return (200, {"name": self.drives[parts[1]]}) if parts[1] in self.drives else (404, {"error": {"message": "Shared drive not found"}})
        if parts == ["files"]:
            how, term = q["q"][5:].split("' and trashed", 1)[0].replace("\\'", "'").split(" '", 1)
            starts = re.compile(r"(?:^|\W)" + re.escape(term), re.I)   # Drive matches a name by how its words start
            rows = [f for f in self.files.values() if (f["name"] == term if how == "=" else starts.search(f["name"])) and f.get("mimeType") != FOLDER]
            if q.get("orderBy") == "modifiedTime desc":
                rows.sort(key=lambda f: str(f["modifiedTime"]), reverse=True)
            size = int(q["pageSize"])
            return 200, {"files": rows[:size], **({"nextPageToken": "more"} if len(rows) > size else {})}
        fid = parts[1]
        if fid not in self.files:
            return 404, {"error": {"message": f"File not found: {fid}."}}
        if fid == self.down:
            return 403, {"error": {"message": "User Rate Limit Exceeded"}}
        if len(parts) == 2 and q.get("alt") == "media":
            return 200, BYTES[:-5] if self.short else BYTES, "video/mp4"
        if len(parts) == 2:
            return 200, self.files[fid]
        if parts[2] == "export":
            return 200, b"what was said\n", q["mimeType"]
        return self.change(method, fid, parts[3] if len(parts) > 3 else "", q, body)

    @staticmethod
    def join(row: dict[str, Any], up: list[dict[str, Any]]) -> None:
        """What comes from above stands beside the row's own part, and the bigger of the two is its role."""
        row["permissionDetails"] += up
        row["role"] = max([row["role"], *(d["role"] for d in up)], key=RANK.index)

    def change(self, method: str, fid: str, pid: str, q: dict[str, str], body: dict[str, Any]) -> tuple[Any, ...] | None:
        rows = self.perms[fid]
        if method == "GET" and self.deaf and self.sent:
            return 403, {"error": {"message": "User Rate Limit Exceeded"}}
        if method == "GET" and self.stale and self.sent and not q.get("pageToken"):
            self.stale -= 1
            return 200, {"permissions": self.before}
        if method == "GET":
            at = int(q.get("pageToken") or 0)   # one a page: a reader of the first page alone misses the rest
            return 200, {"permissions": rows[at:at + 1], **({"nextPageToken": str(at + 1)} if at + 1 < len(rows) else {})}
        self.before = self.before if self.sent else [dict(p) for p in rows]
        self.sent.append((body, q))
        if method in self.refuse:
            return 403, {"error": {"message": "User Rate Limit Exceeded"}}
        row = next((p for p in rows if p["id"] == pid), None)
        who = body.get("emailAddress") or (row or {}).get("emailAddress", "")
        fault = self.fault.get(who, "")
        if fault == "unknown":
            return 400, {"error": {"message": "Bad Request. User message: \"no Google account for this address\""}}
        if fault == "acl":
            return 400, {"error": {"message": "Bad Request", "errors": [{"reason": "invalidSharingRequest", "message": "ACL change not allowed."}]}}
        if fault == "revoke":
            self.revoked = True
            return 401, {"error": {"message": "Invalid Credentials"}}
        if fault != "ignored":
            up = [d for p in rows if p["id"] == (pid or f"p-{self.alias.get(who, who)}") for d in p.get("permissionDetails") or [] if d["inherited"]]
            if method == "DELETE" and up and row:
                row.update(role=up[0]["role"], permissionDetails=up)
            elif method == "DELETE":
                self.perms[fid] = [p for p in rows if p["id"] != pid]
            elif method == "PATCH" and row:
                row.update(perm(pid, who, body["role"], type=row["type"]))
                self.join(row, up)
            else:
                who = self.alias.get(who, who)
                pid = f"p-{who}"
                self.perms[fid] = [p for p in rows if p["id"] != pid]   # one person, one permission: the new role stands
                self.perms[fid].append(perm(pid, who, body["role"], type="group" if "group" in fault else "user"))
                self.join(self.perms[fid][-1], up)
        if fault == "slow":
            self.slow.wait(60)
        if fault.startswith("silent"):
            return None
        if fault.startswith("nomail") and method == "POST":   # Google's own shape: the change is made, and the words stand in `errors` alone
            return 400, {"error": {"code": 400, "message": "Bad Request", "errors": [{"domain": "global", "reason": "invalidSharingRequest", "message":
                         f"Bad Request. User message: \"Sorry, the items were successfully shared but emails could not be sent to {who}.\""}]}}
        if fault.startswith("503"):
            return 503, {"error": {"message": "Backend Error"}}
        return (204, b"") if method == "DELETE" else \
            (200, next((dict(p) for p in self.perms[fid] if p["id"] == pid and not self.terse), {"id": pid}))


STUB = Stub()


class Case(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        STUB.reset()
        self.store = T / "login.json"
        self.store.write_text(json.dumps({"client_id": "cid0", "client_secret": "sec0", "refresh_token": "ref0"}))
        self.cwd = T / "u"
        seams = {f"DRIVE_LIMITS_{name}": at for name, at in (
            ("API", STUB.url), ("TOKEN_URL", STUB.url + "/token"), ("TOKENINFO_URL", STUB.url + "/tokeninfo"), ("TOKEN_FILE", str(self.store)))}
        self.env = {**os.environ, "CLAUDE_CODE_SESSION_ATTENDED": "1", **seams}
        self.registry([common.host_name()])

    def registry(self, berths: list[str], *, client: tuple[str, ...] = ("client-repo",), more: tuple[str, ...] = ()) -> None:
        cfg, projects = T / "cfg", T / "u" / "projects"
        (cfg / "wharf").mkdir(parents=True, exist_ok=True)
        (cfg / "wharf" / "repos.json").write_text(json.dumps({
            "repos": {k: {} for k in ("open-repo", "client-repo", *more)},
            "scopes": {"shop": {"repos": ["open-repo"]}, "client": {"confidential": True, "repos": list(client), "berths": berths}}}))
        for repo in ("open-repo", "client-repo"):
            if not (projects / repo / ".git").exists():
                (projects / repo).mkdir(parents=True, exist_ok=True)
                subprocess.run(["git", "init", "-q", str(projects / repo)], check=True)

    def run_rig(self, *args: str, code: int = 0, **env: str) -> str:
        r = subprocess.run([sys.executable, str(BIN), *args], cwd=self.cwd, env={**self.env, **env}, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=90)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, code, out)
        for word in ("acc0", "ref0", "sec0"):
            self.assertNotIn(word, out)
        return out

    def roles(self, fid: str = "fileMine0001") -> dict[str, str]:
        return {p["emailAddress"]: p["role"] for p in STUB.perms[fid] if p.get("emailAddress")}


class Share(Case):
    def test_share_two_read_and_take_back(self) -> None:
        out = self.run_rig("share", "fileMine0001", "--to", ANN, BOB)
        self.assertIn(f"OK    {ANN}: viewer", out)
        self.assertEqual(self.roles(), {OWNER: "owner", ANN: "reader", BOB: "reader"})
        self.assertEqual([q["sendNotificationEmail"] for _, q in STUB.sent], ["true", "true"])
        self.assertIn(ANN, self.run_rig("access", "https://drive.google.com/file/d/fileMine0001/view?usp=sharing"))
        self.run_rig("unshare", "fileMine0001", "--from", ANN)
        self.assertEqual(self.roles(), {OWNER: "owner", BOB: "reader"})
        self.assertIn("not on the file by that address", self.run_rig("unshare", "fileMine0001", "--from", ANN, code=2))

    def test_an_option_given_twice_drops_nobody(self) -> None:
        self.run_rig("share", "fileMine0001", "--to", ANN, "--to", BOB)
        self.assertEqual(set(self.roles()), {OWNER, ANN, BOB})
        self.run_rig("unshare", "fileMine0001", "--from", ANN, "--from", BOB)
        self.assertEqual(set(self.roles()), {OWNER})

    def test_an_alias_is_said_and_never_passes_as_taken_back(self) -> None:
        STUB.alias[f"acct-a.other{AT}example.com"] = ANN
        self.assertIn(f"(Drive lists {ANN})", self.run_rig("share", "fileMine0001", "--to", f"acct-a.other{AT}example.com"))
        self.run_rig("unshare", "fileMine0001", "--from", f"acct-a.other{AT}example.com", code=2)
        self.assertIn(ANN, self.roles())
        STUB.perms["fileMine0001"][-1] = perm(f"p-{ANN}", ANN, "writer")
        out = self.run_rig("share", "fileMine0001", "--to", f"acct-a.other{AT}example.com", code=3)
        self.assertIn(f"is {ANN}, who was editor already: made viewer, and the old role (editor) is given back", out)
        self.assertEqual(self.roles()[ANN], "writer")
        STUB.sent.clear()
        STUB.deaf = True   # the role goes back though nothing reads any more, and the line does not claim it
        out = self.run_rig("share", "fileMine0001", "--to", f"acct-a.other{AT}example.com", code=3)
        self.assertIn("NOT PROVED TO BE BACK", out)
        self.assertEqual(self.roles()[ANN], "writer")

    def test_a_bigger_role_through_a_link_or_the_domain_stops_it(self) -> None:
        for row in ({"type": "anyone"}, {"type": "domain", "domain": "Example.com"}):
            STUB.perms["fileMine0001"][1:] = [{"id": "wide", "role": "writer", **row}]
            self.assertIn("already editor through", self.run_rig("share", "fileMine0001", "--to", ANN, code=2))
        STUB.perms["fileMine0001"][1:] = [{"id": "wide", "role": "writer", "type": "domain", "domain": "example.org"}]
        self.assertIn("note: 1 group, domain or link", self.run_rig("share", "fileMine0001", "--to", ANN))

    def test_dry_run_writes_nothing_even_unattended(self) -> None:
        STUB.perms["fileMine0001"].append(perm("p-bob", BOB, "commenter"))
        out = self.run_rig("share", "fileMine0001", "--to", ANN, BOB, "--role", "commenter", "--dry-run", CLAUDE_UNATTENDED="1")
        self.assertIn("Weekly call.mp4  (My Drive)", out)
        self.assertIn(f"{ANN} as commenter, with Google's mail", out)
        self.assertIn(f"{BOB} as commenter: already so", out)
        self.run_rig("unshare", "fileMine0001", "--from", BOB, "--dry-run")
        self.assertEqual(STUB.sent, [])

    def test_quiet_and_already_shared(self) -> None:
        self.run_rig("share", "fileMine0001", "--to", ANN, "--quiet")
        self.assertEqual(STUB.sent[0][1]["sendNotificationEmail"], "false")
        self.assertIn("viewer, already", self.run_rig("share", "fileMine0001", "--to", ANN.upper()))
        self.assertEqual(len(STUB.sent), 1)

    def test_viewer_is_raised_to_commenter_when_asked(self) -> None:
        STUB.perms["fileMine0001"].append(perm("p-ann", ANN, "reader"))
        self.run_rig("share", "fileMine0001", "--to", ANN, "--role", "commenter")
        self.assertEqual(self.roles()[ANN], "commenter")

    def test_a_bigger_role_stops_the_whole_share(self) -> None:
        STUB.perms["fileMine0001"].append(perm("p-ed", ED, "writer"))
        out = self.run_rig("share", "fileMine0001", "--to", ANN, ED, code=2)
        self.assertIn(f"{ED} is already editor", out)
        self.assertEqual((STUB.sent, self.roles()[ED]), ([], "writer"))

    def test_gmail_spellings_are_one_person(self) -> None:
        STUB.perms["fileMine0001"].append(perm("p-ed", f"acct.ed{AT}gmail.com", "writer"))
        self.run_rig("share", "fileMine0001", "--to", f"acctEd+x{AT}googlemail.com", code=2)
        self.assertEqual(STUB.sent, [])

    def test_unknown_address_alone_changes_nothing(self) -> None:
        STUB.fault[GHOST] = "unknown"
        self.assertIn("no Google account", self.run_rig("share", "fileMine0001", "--to", GHOST, code=2))

    def test_partial_failure_names_both(self) -> None:
        STUB.fault[GHOST] = "unknown"
        out = self.run_rig("share", "fileMine0001", "--to", GHOST, ANN, code=3)
        self.assertIn(f"FAIL  {GHOST}", out)
        self.assertIn(f"OK    {ANN}: viewer", out)

    def test_accepted_but_missing_is_a_failure(self) -> None:
        STUB.fault[ANN] = "ignored"
        self.assertIn("not on the file when read back", self.run_rig("share", "fileMine0001", "--to", ANN, code=3))

    def test_no_answer_is_settled_by_the_read_back(self) -> None:
        STUB.fault[ANN] = "silent"
        self.assertIn("OK ", self.run_rig("share", "fileMine0001", "--to", ANN))
        self.assertEqual(len(STUB.sent), 1)   # never sent twice

    def test_login_revoked_between_two_people(self) -> None:
        STUB.fault[BOB] = "revoke"
        out = self.run_rig("share", "fileMine0001", "--to", ANN, BOB, code=3)
        self.assertIn(f"{ANN}: Drive took the change, not read back", out)
        self.assertRegex(out, rf"FAIL +{BOB}: Drive refused the login")
        self.assertIn("not proved", out)

    def test_a_group_is_no_person(self) -> None:
        STUB.fault[ANN] = "group"
        self.assertIn("a group, not a person: taken back", self.run_rig("share", "fileMine0001", "--to", ANN, code=3))
        self.assertEqual(set(self.roles()), {OWNER})
        STUB.perms["fileMine0001"].append(perm("p-team", ANN, "reader", type="group"))
        self.assertIn("a group, not a person", self.run_rig("share", "fileMine0001", "--to", ANN, code=2))

    def test_a_stopped_command_settles_the_change_in_hand_and_says_so(self) -> None:
        old = signal.signal(signal.SIGINT, signal.default_int_handler)   # check.sh's `&` left it ignored, for a child too
        self.addCleanup(signal.signal, signal.SIGINT, old)
        for ask in (signal.SIGINT, signal.SIGTERM):
            STUB.reset()
            STUB.fault.update({ED: "group", ANN: "slow"})
            run = subprocess.Popen([sys.executable, str(BIN), "share", "fileMine0001", "--to", ED, ANN, BOB], cwd=self.cwd, env=self.env,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            end = time.monotonic() + 60
            while ANN not in self.roles() and run.poll() is None and time.monotonic() < end:
                time.sleep(0.05)
            self.assertEqual(set(self.roles()), {OWNER, ANN})   # the group is off before the next person is asked for
            run.send_signal(ask)
            time.sleep(0.3)
            STUB.slow.set()
            out = run.communicate(timeout=60)[0]
            self.assertEqual(run.returncode, -ask if ask == signal.SIGINT else 3, out)   # a shell's loop ends on the first alone
            for line in (rf"FAIL +{ED}: that address is a group, not a person: taken back", rf"OK +{ANN}: viewer\n",
                         rf"FAIL +{BOB}: not tried: the command was stopped"):
                self.assertRegex(out, line)
            self.assertEqual(set(self.roles()), {OWNER, ANN})

    def test_a_group_is_taken_back_though_the_list_does_not_read(self) -> None:
        STUB.fault[ANN], STUB.deaf = "group", True
        out = self.run_rig("share", "fileMine0001", "--to", BOB, ANN, code=3)
        self.assertRegex(out, rf"FAIL +{ANN}: that address is a group, not a person: NOT PROVED TO BE OFF THE FILE")
        self.assertRegex(out, rf"\? +{BOB}: Drive took the change, not read back")
        self.assertEqual(set(self.roles()), {OWNER, BOB})

    def test_a_group_told_by_the_list_alone_is_taken_back(self) -> None:
        STUB.fault[ANN], STUB.terse = "group", True
        self.assertIn("a group, not a person: taken back", self.run_rig("share", "fileMine0001", "--to", ANN, code=3))
        self.assertEqual(set(self.roles()), {OWNER})

    def test_a_reader_that_went_away_is_no_nothing_changed(self) -> None:
        for more in ({}, {"PYTHONUNBUFFERED": "1"}):
            away, end = os.pipe()
            os.close(away)
            r = subprocess.run([sys.executable, str(BIN), "share", "fileMine0001", "--to", ANN], cwd=self.cwd, env={**self.env, **more},
                               stdin=subprocess.DEVNULL, stdout=end, stderr=subprocess.PIPE, text=True, timeout=90)
            os.close(end)
            self.assertEqual(r.returncode, 3, r.stderr)
            self.assertIn("after a change was sent", r.stderr)
            STUB.perms["fileMine0001"][1:] = []

    def ended(self, args: list[str], redirect: str, **env: str) -> int:
        """The exit code of the command under a shell's REDIRECT, where fd 9 is a pipe nobody reads."""
        away, end = os.pipe()
        os.close(away)
        try:
            return subprocess.run(["/bin/sh", "-c", f'exec "$@" {redirect.replace("9", str(end))}', "sh", sys.executable, str(BIN), *args],
                                  cwd=self.cwd, env={**self.env, **env}, stdin=subprocess.DEVNULL, capture_output=True, pass_fds=(end,),
                                  timeout=90).returncode
        finally:
            os.close(end)

    def test_output_that_cannot_be_written(self) -> None:
        share = ["share", "fileMine0001", "--to", ANN]
        for more in ({}, {"PYTHONUNBUFFERED": "1"}):
            self.assertEqual(self.ended(share, ">&9 2>&9", **more), 3)
            self.assertEqual(self.roles().pop(ANN), "reader")
            STUB.perms["fileMine0001"][1:] = []
            STUB.fault[ANN] = "group"   # the group comes off though nothing can be said
            self.assertEqual(self.ended(share, ">&9", **more), 3)
            self.assertEqual(set(self.roles()), {OWNER})
            STUB.fault.clear()
        self.assertEqual(self.ended(share, ">&-"), 0)
        self.assertEqual(self.ended(["share", "fileMine0001", "--to", BOB], ">&- 2>&-"), 0)
        self.assertEqual(self.ended(["access", "fileMine0001"], ">&9"), 2)
        self.assertEqual(self.ended(["download", "fileDoc00001", str(T / "unsaid.txt")], ">&9"), 3)
        self.assertTrue((T / "unsaid.txt").exists())
        STUB.sent.clear()
        STUB.perms["fileMine0001"][1:], STUB.deaf = [], True
        self.assertEqual(self.ended(share, ">&9"), 3)

    def test_an_undo_drive_refused_is_never_told_as_done(self) -> None:
        STUB.fault[ANN], STUB.refuse = "group", {"DELETE"}
        for stale in (1, 0):   # a list that shows the file as it was before the share proves nothing
            STUB.sent.clear()
            STUB.perms["fileMine0001"][1:], STUB.stale = [], stale
            out = self.run_rig("share", "fileMine0001", "--to", ANN, code=3)
            self.assertIn("NOT PROVED TO BE OFF THE FILE (Drive answered HTTP 403", out)
            self.assertEqual("note: 1 group" in out, not stale)

    def test_what_came_from_above_is_left_as_it_was(self) -> None:
        team, other = f"acct-team{AT}example.com", f"acct-t.other{AT}example.com"
        STUB.alias[other] = team
        for kind, had, asked in (("group", "reader", "commenter"), ("group", "reader", "viewer"), ("user", "writer", "viewer")):
            row = perm(f"p-{team}", team, had, type=kind, permissionDetails=[{"inherited": True, "role": had}])
            STUB.perms["fileOpen0001"][1:] = [row]
            STUB.fault[other] = kind
            out = self.run_rig("share", "fileOpen0001", "--to", other, "--role", asked, code=3)
            self.assertIn("through the folder or drive above: what this share added is taken off", out)
            self.assertEqual(STUB.perms["fileOpen0001"][1:], [row])

    def test_a_role_of_its_own_beside_one_from_above_is_given_back(self) -> None:
        other = f"acct-a.other{AT}example.com"
        STUB.alias[other] = ANN
        row = perm(f"p-{ANN}", ANN, "writer", permissionDetails=[{"inherited": False, "role": "reader"}, {"inherited": True, "role": "writer"}])
        STUB.perms["fileOpen0001"].append(json.loads(json.dumps(row)))
        out = self.run_rig("share", "fileOpen0001", "--to", other, "--role", "commenter", code=3)
        self.assertIn("who was editor already: made commenter, and the old role (viewer) is given back", out)
        self.assertEqual(STUB.perms["fileOpen0001"][-1], row)

    def test_a_lost_answer_names_who_was_changed(self) -> None:
        other = f"acct-a.other{AT}example.com"
        STUB.alias[other], STUB.fault[other] = ANN, "silent"
        STUB.perms["fileMine0001"].append(perm(f"p-{ANN}", ANN, "writer"))
        out = self.run_rig("share", "fileMine0001", "--to", other, code=3)
        self.assertIn(f"meanwhile {ANN} is viewer now, editor before", out)
        STUB.perms["fileOpen0001"].append(perm(f"p-{ANN}", ANN, "writer", permissionDetails=[{"inherited": True, "role": "writer"}]))
        out = self.run_rig("share", "fileOpen0001", "--to", other, code=3)   # as big a role from above hides the new one
        self.assertIn(f"meanwhile {ANN} is viewer on the file itself now", out)

    def test_a_share_whose_mail_could_not_be_sent_was_made(self) -> None:
        for STUB.stale in (0, 1):   # a list one read behind is waited for, as after any change that was made
            STUB.sent.clear()
            STUB.perms["fileMine0001"][1:], STUB.fault[ANN] = [], "nomail"
            out = self.run_rig("share", "fileMine0001", "--to", ANN)
            self.assertIn(f"OK    {ANN}: viewer; Google says it shared the file but could not send its mail: tell them yourself", out)
        STUB.fault[ANN], STUB.perms["fileMine0001"][1:] = "acl", []   # the same reason, and nothing was shared
        self.assertIn(f"FAIL  {ANN}: Drive answered HTTP 400: ACL change not allowed.", self.run_rig("share", "fileMine0001", "--to", ANN, code=2))
        other = f"acct-a.other{AT}example.com"
        STUB.alias[other], STUB.fault[other] = ANN, "nomail"
        STUB.perms["fileMine0001"][1:] = [perm(f"p-{ANN}", ANN, "writer")]
        out = self.run_rig("share", "fileMine0001", "--to", other, code=3)
        self.assertIn(f"meanwhile {ANN} is viewer now, editor before", out)

    def test_a_name_the_terminal_cannot_spell(self) -> None:
        STUB.files["fileMine0001"]["name"] = "R\u00e9union.mp4"
        self.assertIn("OK ", self.run_rig("share", "fileMine0001", "--to", ANN, PYTHONIOENCODING="ascii"))

    def test_a_group_whose_answer_was_lost_is_taken_back_too(self) -> None:
        for fault in ("silent group", "503 group", "nomail group"):
            STUB.fault[ANN] = fault
            out = self.run_rig("share", "fileMine0001", "--to", ANN, code=3)
            self.assertIn(f"FAIL  {ANN}: that address is a group, not a person: taken back", out)
            self.assertNotIn("note:", out)
            self.assertEqual(set(self.roles()), {OWNER})

    def test_a_listed_group_changed_by_its_other_address_is_said(self) -> None:
        team, other = f"acct-team{AT}example.com", f"acct-t.other{AT}example.com"
        STUB.alias[other], STUB.fault[other] = team, "group"
        for old, asked in (("writer", "viewer"), ("reader", "commenter")):
            STUB.perms["fileMine0001"][1:] = [perm(f"p-{team}", team, old, type="group")]
            out = self.run_rig("share", "fileMine0001", "--to", other, "--role", asked, code=3)
            self.assertIn(f"on the file before: made {asked}, and the old role ({'editor' if old == 'writer' else 'viewer'}) is given back", out)
            self.assertEqual(self.roles()[team], old)


class Stops(Case):
    def test_refused_before_any_request(self) -> None:
        for args in (["--to", "example.com"], ["--to", "anyone"], ["--to", ANN + "," + BOB], ["--to", ANN, "--role", "editor"],
                     ["--to", ANN, "--role", "writer"]):
            self.run_rig("share", "fileMine0001", *args, code=2)
        self.run_rig("share", "fileMine0001", "--to", ANN, code=2, CLAUDE_UNATTENDED="1")
        self.run_rig("share", "fileMine0001", "--to", ANN, code=2, CLAUDE_CODE_SESSION_ATTENDED="0")
        self.run_rig("share", "fileMine0001", "--to", ANN, code=2, CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")
        self.run_rig("unshare", "fileMine0001", "--from", ANN, code=2, CLAUDE_UNATTENDED="1")
        self.assertEqual(STUB.log, [])

    def test_folder_trash_and_a_file_the_login_may_not_share(self) -> None:
        self.run_rig("share", "dirOpen00001", "--to", ANN, code=2)
        STUB.files["fileMine0001"]["trashed"] = True
        self.run_rig("share", "fileMine0001", "--to", ANN, code=2)
        STUB.perms["fileMine0001"].append(perm("p-bob", BOB, "reader"))
        self.run_rig("unshare", "fileMine0001", "--from", BOB)   # who has it opens it in the trash too
        self.assertNotIn(BOB, self.roles())
        STUB.sent.clear()
        STUB.files["fileMine0001"].update(trashed=False, capabilities={"canShare": False})
        self.assertIn("may not change who has the file", self.run_rig("share", "fileMine0001", "--to", ANN, code=2))
        self.assertIn("File not found", self.run_rig("share", "fileGone0001", "--to", ANN, code=2))
        self.assertEqual(STUB.sent, [])

    def test_a_shortcut_is_never_taken_for_its_file(self) -> None:
        STUB.add("fileShort001", "Weekly call.mp4", None, "rootMine0001", mimeType=SHORTCUT, shortcutDetails={"targetId": "fileMine0001"})
        self.assertRegex(self.run_rig("find", "Weekly call.mp4"), r"fileShort001 .*, a shortcut to fileMine0001\)")
        STUB.add("fileShort002", "Pointer", None, "rootMine0001", mimeType=SHORTCUT, shortcutDetails={"targetId": "fileConf0001"})
        for args in (["find", "Pointer"], ["access", "fileShort002"]):   # a confidential scope's file is not even numbered
            self.assertNotIn("fileConf0001", self.run_rig(*args, code=0 if args[0] == "find" else 2))
        for args in (["access", "fileShort001"], ["download", "fileShort001", str(T / "s.mp4")], ["share", "fileShort001", "--to", ANN],
                     ["unshare", "fileShort001", "--from", ANN]):
            self.assertIn("a shortcut: give the file it points at, fileMine0001", self.run_rig(*args, code=2))
        self.assertEqual(STUB.sent, [])

    def test_a_link_that_does_not_read_is_a_refusal(self) -> None:
        for link in ("https://[drive.google.com/x", "https://drive.google.com]/file/d/fileMine0001"):
            self.assertIn("names no Drive file", self.run_rig("access", link, code=2))
        self.assertEqual([path for _, path in STUB.log if path != "/token"], [])

    def test_shared_drive_file(self) -> None:
        STUB.perms["fileOpen0001"].append(perm("p-bob", BOB, "reader", permissionDetails=[{"inherited": True, "role": "reader"}]))
        self.assertIn("viewer, already", self.run_rig("share", "fileOpen0001", "--to", ANN, BOB))
        out = self.run_rig("access", "fileOpen0001")
        self.assertIn("data/open-repo", out)
        self.assertRegex(out, rf"manager +person +{OWNER}  \(inherited\)")
        self.assertRegex(out, rf"viewer +person +{ANN}\n")
        self.assertIn("folder or drive above", self.run_rig("unshare", "fileOpen0001", "--from", ANN, BOB, code=2))
        self.assertIn(ANN, self.roles("fileOpen0001"))

    def test_unshare_owner_kept_and_a_link_noted(self) -> None:
        self.assertIn("is the owner", self.run_rig("unshare", "fileMine0001", "--from", OWNER, code=2))
        STUB.perms["fileMine0001"] += [perm("p-ann", ANN, "reader"), {"id": "any", "type": "anyone", "role": "reader", "allowFileDiscovery": True}]
        self.assertIn("anyone, found by search too", self.run_rig("access", "fileMine0001"))
        self.assertIn("note: 1 group, domain or link", self.run_rig("unshare", "fileMine0001", "--from", ANN))
        STUB.perms["fileMine0001"].append(perm("p-bob", BOB, "reader"))
        STUB.fault[BOB] = "ignored"
        self.assertIn("still viewer", self.run_rig("unshare", "fileMine0001", "--from", BOB, code=3))


class Scope(Case):
    def test_outside_the_scope_its_file_is_closed_and_unnamed(self) -> None:
        for args in (["access", "fileConf0001"], ["share", "fileConf0001", "--to", ANN], ["download", "fileConf0001", str(T / "x")]):
            self.assertNotIn("Hidden", self.run_rig(*args, code=2))
        out = self.run_rig("find", "call")
        self.assertIn("fileOpen0001", out)
        self.assertNotIn("fileConf0001", out)
        self.assertNotIn("Hidden", out)
        self.assertIn("2 more not shown", out)   # the scope's file and the secrets folder's
        self.assertEqual(STUB.sent, [])

    def test_inside_the_scope(self) -> None:
        self.cwd = T / "u" / "projects" / "client-repo"
        self.assertIn("Hidden call.mp4", self.run_rig("share", "fileConf0001", "--to", ANN))
        self.assertIn("open project's file", self.run_rig("share", "fileOpen0001", "--to", ANN, code=2))
        self.run_rig("access", "fileOpen0001")
        self.assertIn("own folder alone", self.run_rig("download", "fileConf0001", str(T / "u" / "projects" / "open-repo" / "c.mp4"), code=2))
        inside = self.cwd / "c.mp4"
        self.run_rig("download", "fileConf0001", str(inside))
        inside.unlink()
        nested = self.cwd / "vendor" / "openlib"
        subprocess.run(["git", "init", "-q", str(nested)], check=True)
        self.addCleanup(shutil.rmtree, nested.parent)
        self.assertIn("own folder alone", self.run_rig("download", "fileConf0001", str(nested / "c.mp4"), code=2))
        self.registry(["another-host"])
        self.assertIn("no berth", self.run_rig("access", "fileConf0001", code=2))

    def test_a_registry_that_does_not_read_judges_nothing(self) -> None:
        (T / "cfg" / "wharf" / "repos.json").write_text("{torn")
        self.run_rig("access", "fileMine0001", code=2)
        self.assertEqual(STUB.log, [])

    def test_an_overlay_without_a_registry_judges_nothing(self) -> None:
        self.assertIn("no scope registry", self.run_rig("access", "fileConf0001", code=2, CLAUDE_REPOS_JSON=str(T / "gone.json")))
        (T / "cfg" / "wharf" / "repos.json").unlink()
        marker = T / "cfg" / "regatta" / "overlay"   # a link to nothing: an overlay was meant here
        marker.parent.mkdir()
        self.addCleanup(shutil.rmtree, marker.parent)
        marker.symlink_to(T / "gone")
        self.assertIn("no scope registry", self.run_rig("access", "fileConf0001", code=2))
        self.assertEqual(STUB.log, [])

    def test_a_registry_that_comes_back_after_the_first_read_judges_nothing(self) -> None:
        reg = T / "cfg" / "wharf" / "repos.json"
        reg.rename(reg.with_name("later.json"))
        (T / "cfg" / "regatta").mkdir()
        self.addCleanup(shutil.rmtree, T / "cfg" / "regatta")
        (T / "cfg" / "regatta" / "overlay").symlink_to(T / "gone")
        late = ("import os, sys; sys.path.insert(0, sys.argv[1]); import drivelib; peers = drivelib.load_peers(); first = peers[1].caller_scope\n"
                "def then(*a, **k):\n    got = first(*a, **k); os.path.exists(sys.argv[2]) or os.rename(sys.argv[3], sys.argv[2]); return got\n"
                "peers[1].caller_scope = then; drivelib.load_peers = lambda: peers\n"
                "try:\n    drivelib.Rig(); print('judged')\nexcept drivelib.Refused as e:\n    print(e)\n")
        r = subprocess.run([sys.executable, "-c", late, str(MOD / "lib"), str(reg), str(reg.with_name("later.json"))], cwd=self.cwd, env=self.env,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
        self.assertTrue(reg.exists())
        self.assertIn("no scope registry", r.stdout, r.stderr)

    def test_two_confidential_scopes_prove_no_transcripts_folder(self) -> None:
        self.transcripts()
        self.cwd = T / "u" / "projects" / "client-repo"
        self.assertIn("Hidden", self.run_rig("access", "fileConf0001"))
        book = T / "cfg" / "wharf" / "repos.json"
        reg = json.loads(book.read_text())
        reg["scopes"]["other"] = {"confidential": True, "repos": ["other-repo"], "berths": [common.host_name()]}
        book.write_text(json.dumps(reg))
        self.assertIn("does not prove its scope", self.run_rig("access", "fileConf0001", code=2))

    def test_a_place_that_does_not_read_is_refused(self) -> None:
        name = STUB.drives.pop("drvData00001")   # the login is no member of the drive
        self.assertNotIn("Hidden", self.run_rig("access", "fileConf0001", code=2))
        STUB.drives["drvData00001"] = name
        del STUB.files["dirSecret001"]["parents"]
        STUB.files["dirSecret001"]["name"] = "calls"
        self.assertNotIn("Hidden", self.run_rig("access", "fileConf0001", code=2))
        del STUB.files["dirSecret001"]
        self.assertNotIn("Hidden", self.run_rig("access", "fileConf0001", code=2))

    def test_the_fence_needs_no_share_names_and_no_exact_case(self) -> None:
        STUB.drives["drvData00001"] = "renamed_share"
        STUB.files["dirSecret001"]["name"] = "Client-Repo"
        self.assertNotIn("Hidden", self.run_rig("access", "fileConf0001", code=2))
        STUB.files["dirVault0001"]["name"] = "_Secrets"
        self.run_rig("access", "fileKeys0001", code=2)

    def transcripts(self) -> None:
        STUB.add("dirTrans0001", "transcripts", "drvData00001", "drvData00001", mimeType=FOLDER)
        STUB.files["dirSecret001"]["parents"] = STUB.files["dirOpen00001"]["parents"] = ["dirTrans0001"]

    def test_transcripts_are_their_repos_own(self) -> None:
        self.transcripts()
        self.assertNotIn("Hidden", self.run_rig("access", "fileConf0001", code=2))
        for name in ("open-repo", "a-worktree-long-gone"):   # a confidential repo's worktree may be named as an open repo
            STUB.files["dirOpen00001"]["name"] = name
            self.assertIn("does not prove its scope", self.run_rig("access", "fileOpen0001", code=2))
            self.assertIn("does not prove its scope", self.run_rig("access", "dirOpen00001", code=2))
        STUB.add("fileLoose001", "Loose call.mp4", "drvData00001", "dirTrans0001")   # straight in it: no repo's
        self.run_rig("access", "fileLoose001")

    def test_a_glob_takes_the_transcripts_of_its_own_repos_alone(self) -> None:
        self.transcripts()
        here = [common.host_name()]
        STUB.files["dirSecret001"]["name"] = "acme"
        for entry in ("clients/*", "clients*", "Clients/acme", str(T / "u" / "projects" / "clients" / "*")):
            self.registry(here, client=("client-repo", entry), more=("clients/acme",))
            self.cwd = T / "u"
            self.assertNotIn("Hidden", self.run_rig("access", "fileConf0001", code=2))
            self.cwd = T / "u" / "projects" / "client-repo"
            self.assertIn("Hidden", self.run_rig("access", "fileConf0001"))
            self.assertIn("does not prove its scope", self.run_rig("access", "fileOpen0001", code=2))   # not the scope's either
            STUB.files["dirSecret001"]["name"] = "newco"   # the glob could take it, and no repo here is named so
            self.assertIn("does not prove its scope", self.run_rig("access", "fileConf0001", code=2))
            STUB.files["dirSecret001"]["name"] = "acme"

    def test_another_drives_own_transcripts_folder_is_no_projects(self) -> None:
        shares = T / "cfg" / "lighthouse" / "shares"
        shares.parent.mkdir()
        self.addCleanup(shutil.rmtree, shares.parent)
        STUB.add("dirTalks0001", "Transcripts", "drvOther0001", "drvOther0001", mimeType=FOLDER)
        STUB.add("dirTalks0002", "2026", "drvOther0001", "dirTalks0001", mimeType=FOLDER)
        STUB.add("fileTalk0001", "Weekly talk.txt", "drvOther0001", "dirTalks0001")
        STUB.add("fileTalk0002", "Yearly talk.txt", "drvOther0001", "dirTalks0002")
        self.run_rig("access", "fileTalk0001")
        self.assertIn("lighthouse/shares", self.run_rig("access", "fileTalk0002", code=2))   # any drive may be the projects'
        shares.write_text("data:data\nvault:vault\n")
        self.assertIn("Yearly talk.txt", self.run_rig("share", "fileTalk0002", "--to", ANN))
        self.assertIn("fileTalk0002", self.run_rig("find", "Yearly"))
        STUB.files["dirTalks0002"]["name"] = "client-repo"   # a confidential repo's name closes it in any drive
        self.run_rig("access", "fileTalk0002", code=2)

    def test_secrets_folder_is_closed_inside_and_out(self) -> None:
        self.run_rig("download", "fileKeys0001", str(T / "k"), code=2)
        self.assertFalse((T / "k").exists())
        STUB.add("dirVault0002", "_secrets", None, "dirUnread0001", mimeType=FOLDER)   # the folder above it does not read
        STUB.add("fileKeys0002", "call.env", None, "dirVault0002")
        self.assertIn("secrets or contacts", self.run_rig("access", "fileKeys0002", code=2))
        STUB.files["dirVault0002"]["name"] = "calls"
        self.assertIn("(calls)", self.run_rig("access", "fileKeys0002"))


class Find(Case):
    def test_name_with_a_quote_and_exact_first(self) -> None:
        STUB.add("fileQuote001", "Ann's call", None, "rootMine0001")
        STUB.add("fileQuote002", "Ann's call, later", None, "rootMine0001", modifiedTime="2026-12-29T10:00:00Z")
        out = self.run_rig("find", "Ann's call")
        self.assertTrue(out.startswith("fileQuote001"), out)
        self.assertIn("no file this session", self.run_rig("find", "no such", code=2))
        self.run_rig("find", "eekly", code=2)
        (self.cwd / "Weekly call.mp4").write_text("a copy")   # a bare name is a name, whatever stands in this folder
        self.addCleanup((self.cwd / "Weekly call.mp4").unlink)
        self.assertIn("fileMine0001", self.run_rig("find", "Weekly call.mp4"))

    def test_the_exact_name_and_the_newest_among_many(self) -> None:
        STUB.add("fileExact001", "Weekly sync", None, "rootMine0001", modifiedTime="2026-01-01T10:00:00Z")
        for i in range(120):
            STUB.add(f"fileMany{i:04}", f"Weekly sync {i}", None, "rootMine0001", modifiedTime=f"2026-06-{i // 24 + 1:02}T{i % 24:02}:00:00Z")
        out = self.run_rig("find", "Weekly sync").splitlines()
        self.assertEqual([ln.split()[0] for ln in out[:2]], ["fileExact001", "fileMany0119"])
        self.assertIn("more match: give more of the name", out)
        for i in range(120):
            STUB.files[f"fileMany{i:04}"].update(driveId="drvData00001", parents=["dirSecret001"])
        out = self.run_rig("find", "Weekly syn", code=2)
        self.assertIn("this session may see none of the newest that match", out)
        self.assertNotIn("no file this session", out)

    def test_drives_own_error_is_not_told_as_a_hidden_file(self) -> None:
        STUB.down = "dirOpen00001"
        self.assertIn("Rate Limit", self.run_rig("find", "Open call", code=2))

    def test_a_recording_named_by_its_date(self) -> None:
        STUB.add("fileMeet0001", "Weekly - 2026/12/28 10:00 PST - Recording", None, "rootMine0001")
        self.assertIn("fileMeet0001", self.run_rig("find", "Weekly - 2026/12/28"))

    def test_synced_path(self) -> None:
        tool, path = T / "xattr", T / "mount" / "a synced call.mp4"
        path.parent.mkdir()
        path.write_bytes(BYTES)
        self.env["REGATTA_DRIVE_ROOTS"] = str(path.parent)
        for said, code in (("fileMine0001", 0), ("local-12345678", 2), ("", 2)):
            tool.write_text(f"#!/bin/sh\n[ \"$1 $2\" = '-p com.google.drivefs.item-id#S' ] && [ -f \"$3\" ] && echo '{said}'\n")
            tool.chmod(0o755)
            out = self.run_rig("find", str(path), code=code, DRIVE_RIG_XATTR=str(tool))
            self.assertEqual("fileMine0001  Weekly call.mp4" in out, code == 0)
        tool.write_text("#!/bin/sh\necho fileMine0001\n")   # cp keeps the attribute: the copy is not the file on Drive
        (T / "cut copy.mp4").write_text("y")
        self.assertIn("a copy outside Drive", self.run_rig("share", str(T / "cut copy.mp4"), "--to", ANN, code=2, DRIVE_RIG_XATTR=str(tool)))
        path.write_bytes(BYTES[:-9])   # a cut copy inside Drive's own folder, the original's id still on it
        self.assertIn("not the one Drive holds", self.run_rig("share", str(path), "--to", ANN, code=2, DRIVE_RIG_XATTR=str(tool)))
        self.assertEqual(STUB.sent, [])

    def test_a_path_through_a_link_is_the_file_it_opens(self) -> None:
        drive, here, tool = T / "mount-link", T / "u" / "here", T / "xattr-link"
        (drive / "calls").mkdir(parents=True)
        here.mkdir()
        (here / "calls").symlink_to(drive / "calls")
        (drive / "n.gdoc").write_text("fileDoc00001")
        (here / "n.gdoc").write_text("fileSheet001")   # a copy beside the link, with another document's id
        tool.write_text('#!/bin/sh\ncat "$3"\n')
        tool.chmod(0o755)
        self.env.update(REGATTA_DRIVE_ROOTS=str(drive), DRIVE_RIG_XATTR=str(tool))
        self.cwd = here
        self.assertIn("fileDoc00001", self.run_rig("find", "calls/../n.gdoc"))

    def test_a_doc_by_its_synced_path(self) -> None:
        tool, stub = T / "xattr-doc", T / "mount-doc" / "Call notes.gdoc"
        tool.write_text("#!/bin/sh\necho fileDoc00001\n")
        tool.chmod(0o755)
        stub.parent.mkdir()
        stub.write_text('{"doc_id": "fileDoc00001"}')   # Drive gives a Doc a size, and this pointer has another
        self.env.update(REGATTA_DRIVE_ROOTS=str(stub.parent), DRIVE_RIG_XATTR=str(tool))
        self.assertIn("fileDoc00001", self.run_rig("find", str(stub)))
        self.run_rig("download", str(stub), str(T / "by-path.txt"))
        self.assertEqual((T / "by-path.txt").read_text(), "what was said\n")

    def test_only_googles_folder_counts_as_drive(self) -> None:
        tool, cloud = T / "xattr-any", T / "u" / "Library" / "CloudStorage"
        tool.write_text("#!/bin/sh\necho fileMine0001\n")
        tool.chmod(0o755)
        for folder, code in (("GoogleDrive-acct", 0), ("Dropbox", 2), ("OneDrive-Work", 2), ("GoogleDriveOld", 2)):
            at = cloud / folder / "call.mp4"
            at.parent.mkdir(parents=True)
            at.write_bytes(BYTES)
            self.run_rig("share", str(at), "--to", ANN, "--dry-run", code=code, DRIVE_RIG_XATTR=str(tool))

    def test_a_name_is_one_line_of_data(self) -> None:
        STUB.files["fileMine0001"]["name"] = "Weekly\ncall\x1b[2J\u202e\u2028\u2029"
        self.assertIn("Weeklycall[2J  (", self.run_rig("access", "fileMine0001"))


class Download(Case):
    def test_bytes_doc_and_never_over_a_file(self) -> None:
        to = T / "rec.mp4"
        self.run_rig("download", "fileMine0001", str(to), CLAUDE_UNATTENDED="1")
        self.assertEqual(to.read_bytes(), BYTES)
        self.assertEqual(to.stat().st_mode & 0o777, 0o600)
        self.run_rig("download", "fileMine0001", str(to), code=2)
        self.run_rig("download", "fileDoc00001", str(T / "notes.txt"))
        self.assertEqual((T / "notes.txt").read_text(), "what was said\n")
        closed = T / "closed"
        closed.mkdir(mode=0o500)
        if os.geteuid():   # root writes there all the same
            self.assertIn("Permission denied", self.run_rig("download", "fileDoc00001", str(closed / "n"), code=2))
        self.assertIn("only a Doc", self.run_rig("download", "fileSheet001", str(T / "s"), code=2))

    def test_a_short_answer_is_not_kept(self) -> None:
        STUB.short = STUB.cut = True
        self.assertIn("broke off", self.run_rig("download", "fileDoc00001", str(T / "short.txt"), code=2))
        self.assertIn("nothing kept", self.run_rig("download", "fileMine0001", str(T / "short.mp4"), code=2))
        self.assertEqual([p.name for p in T.iterdir() if "short" in p.name or "drive-rig" in p.name], [])

    def test_a_rest_that_cannot_be_deleted_is_returned(self) -> None:
        box = T / "box"
        (box / "part").mkdir(parents=True)   # unlink refuses a folder, as a share gone read-only refuses a file
        self.addCleanup(shutil.rmtree, box)
        script = ("import sys, pathlib, json; sys.path.insert(0, sys.argv[1]); import drivelib; "
                  "rest = drivelib.clear(pathlib.Path(sys.argv[2])); print(json.dumps([str(rest[0]), rest[1]]))")
        r = subprocess.run([sys.executable, "-c", script,
                            str(MOD / "lib"), str(box)], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r.stdout)[0], str(box))
        self.assertTrue(json.loads(r.stdout)[1])
        self.assertEqual(r.stderr, "")
        self.assertTrue((box / "part").exists())

    def test_a_saved_file_is_known_though_its_warning_cannot_print(self) -> None:
        script = ("import sys, types; from pathlib import Path; from unittest import mock; sys.path.insert(0, sys.argv[1]); import drivelib\n"
                  "def save(drive, f, dest, cleanup_errors): cleanup_errors.append((dest, 'x')); return 1\n"
                  "class Shut:\n    def write(self, s): raise BrokenPipeError()\n    def flush(self): pass\n"
                  "rig = types.SimpleNamespace(wrote=False, pick=lambda r: ({}, 0), scopes_of=lambda *a: [],"
                  " drive=types.SimpleNamespace(place=lambda f: (0, 0, 0)))\n"
                  "with mock.patch.object(drivelib, 'save', save), mock.patch.object(sys, 'stderr', Shut()):\n"
                  "    try: drivelib.cmd_download(rig, 'x', sys.argv[2]); said = 'no error'\n"
                  "    except BrokenPipeError: said = 'broken pipe'\n"
                  "print(said, rig.wrote)")
        r = subprocess.run([sys.executable, "-c", script, str(MOD / "lib"), str(T / "warned.mp4")], capture_output=True, text=True, check=True)
        self.assertEqual(r.stdout, "broken pipe True\n")

    def test_a_killed_download_leaves_nothing_git_would_take(self) -> None:
        repo = T / "u" / "projects" / "open-repo"
        STUB.stall = threading.Event()
        self.addCleanup(STUB.stall.set)
        run = subprocess.Popen([sys.executable, str(BIN), "download", "fileMine0001", str(repo / "rec.mp4")], cwd=self.cwd, env=self.env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 60
        while not (left := list(repo.glob(".drive-rig.*/part"))) and run.poll() is None and time.monotonic() < end:
            time.sleep(0.05)
        run.kill()
        run.wait()
        self.assertEqual(len(left), 1)
        self.addCleanup(shutil.rmtree, left[0].parent)
        said = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "-uall"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(said, "")


class Login(Case):
    def gcloud(self, body: str) -> str:
        self.store.unlink()
        tool = T / "gcloud"
        tool.write_text("#!/bin/sh\n" + body + "\n")
        tool.chmod(0o755)
        return str(tool)

    def test_own_client(self) -> None:
        out = self.run_rig("check")
        self.assertIn(f"{OWNER}, by its own client; no end date", out)
        self.assertNotIn("owed", out)

    def test_own_client_revoked_names_one_command(self) -> None:
        STUB.refresh = "bad"
        self.assertRegex(self.run_rig("check", code=1), rf"Run: {re.escape(str(BIN))} login\n")
        self.run_rig("share", "fileMine0001", "--to", ANN, code=4)
        STUB.refresh, STUB.revoked = "ok", True
        self.assertIn("drive-rig check", self.run_rig("access", "fileMine0001", code=4))
        self.assertRegex(self.run_rig("check", code=1), rf"Drive refused it\. Run: {re.escape(str(BIN))} login\n")

    def test_gcloud_serves_and_the_own_client_is_owed(self) -> None:
        tool = self.gcloud("echo acc0")
        out = self.run_rig("check", DRIVE_LIMITS_GCLOUD=tool)
        self.assertIn("by gcloud", out)
        self.assertIn("owed  its own client", out)
        self.run_rig("share", "fileMine0001", "--to", ANN, DRIVE_LIMITS_GCLOUD=tool)

    def test_gcloud_lapsed_or_none(self) -> None:
        tool = self.gcloud("echo 'ERROR: Reauthentication failed. cannot prompt during non-interactive execution.' >&2; exit 1")
        self.assertRegex(self.run_rig("check", code=1, DRIVE_LIMITS_GCLOUD=tool), r"Reauthentication failed.*Run: gcloud auth login --enable-gdrive-access\nowed .*login --client")
        self.assertIn(f"Run: {BIN} login --client", self.run_rig("check", code=1))

    def test_gcloud_without_drive_access_says_so(self) -> None:
        STUB.gscope = "https://www.googleapis.com/auth/cloud-platform"
        self.assertRegex(self.run_rig("check", code=1, DRIVE_LIMITS_GCLOUD=self.gcloud("echo acc0")),
                         r"has no Drive access\. Run: gcloud auth login --enable-gdrive-access\nowed ")

    def test_login_with_the_file_then_with_the_kept_client(self) -> None:
        self.store.unlink()
        self.assertIn("--client", self.run_rig("login", code=4))
        client = T / "client.json"
        client.write_text(json.dumps({"installed": {"client_id": "cid0", "client_secret": "sec0"}}))
        browser = T / "browser.py"
        browser.write_text("import sys, urllib.parse as p, urllib.request as r\n"
                           "q = p.parse_qs(p.urlsplit(sys.argv[1]).query)\n"
                           "r.urlopen(q['redirect_uri'][0] + '/?' + p.urlencode({'code': 'c0', 'state': q['state'][0]})).read()\n")
        env = {"DRIVE_LIMITS_OAUTH_BROWSER": f"{sys.executable} {browser}", "DRIVE_LIMITS_LOGIN_WAIT": "30"}
        self.assertIn("by its own client", self.run_rig("login", "--client", str(client), **env))
        client.unlink()
        self.assertIn("by its own client", self.run_rig("login", **env))
        self.assertEqual(json.loads(self.store.read_text())["client_id"], "cid0")
        self.run_rig("login", code=2, CLAUDE_UNATTENDED="1", **env)

    def test_a_host_that_keeps_no_login_is_sent_to_gcloud(self) -> None:
        # drive-limits keeps a login in a Mac's Keychain alone; the real command, told it runs on Linux
        away = "import runpy, sys; sys.platform = 'linux'; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
        env = {k: v for k, v in self.env.items() if k != "DRIVE_LIMITS_TOKEN_FILE"}
        for body, code, said in (("echo acc0", 0, "by gcloud"), ("exit 1", 1, "Run: gcloud auth login --enable-gdrive-access")):
            tool = T / "gcloud-away"
            tool.write_text("#!/bin/sh\n" + body + "\n")
            tool.chmod(0o755)
            r = subprocess.run([sys.executable, "-c", away, str(BIN), "check"], cwd=self.cwd, env={**env, "DRIVE_LIMITS_GCLOUD": str(tool)},
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
            self.assertIn(said, r.stdout)
            self.assertNotIn("--client", r.stdout)
        r = subprocess.run([sys.executable, "-c", away, str(BIN), "login"], cwd=self.cwd, env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=90)
        self.assertIn("Run: gcloud auth login", r.stderr)

    def test_the_token_goes_to_google_or_this_host_alone(self) -> None:
        self.assertIn("no login is sent there", self.run_rig("access", "fileMine0001", code=2, DRIVE_LIMITS_API="https://drive.example.com/v3"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
