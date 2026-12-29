#!/usr/bin/env python3
"""A stub of Google's token endpoint and the Drive v3 calls drive-limits makes, for tests/drive_limits.sh.

    drive_stub.py STATE PORTFILE LOG

STATE is a JSON file read and written on every request, so a case seeds it and reads it back:
{"drives": [{"id", "name"}], "files": {id: {"name", "parent", "limited", "trashed"}},
 "extra": {id: [permission, …]}, "scope": the scope a code exchange grants, "refresh": "ok"|"bad",
 "gscope": the scopes tokeninfo reads on gcloud's token}.
A folder's permissions: one Manager (`organizer`), one member, who reads the contents as
`fileOrganizer` unless the folder is limited (then `view: metadata`), plus STATE's `extra` for it.
Each request is one line in LOG: METHOD PATH. The port it listens on goes to PORTFILE.
Answers only what the query's `fields` select would carry; refuses a field it does not know.
"""
import json
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

STATE, PORTFILE, LOG = sys.argv[1:4]
SCOPE = "https://www.googleapis.com/auth/drive"


def load():
    with open(STATE, encoding="utf-8") as f:
        return json.load(f)


def save(d):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)


def perms(d, fid):
    f = d["files"][fid]
    member = {"id": "m1", "type": "user", "role": "fileOrganizer", "emailAddress": "acct-member"}
    if f.get("limited"):
        member["view"] = "metadata"
    return [{"id": "o1", "type": "user", "role": "organizer", "emailAddress": "acct-owner"}, member] \
        + d.get("extra", {}).get(fid, [])


class H(BaseHTTPRequestHandler):
    def answer(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n).decode() if n else ""

    def log(self):
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{self.command} {urllib.parse.urlsplit(self.path).path}\n")

    def authed(self):
        if self.headers.get("Authorization") != "Bearer at":
            self.answer(401, {"error": {"message": "no token"}})
            return False
        return True

    def handle_any(self):
        self.log()
        u = urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        d = load()
        if u.path == "/token":
            form = {k: v[0] for k, v in urllib.parse.parse_qs(self.body()).items()}
            if form.get("grant_type") == "refresh_token":
                if d.get("refresh") == "bad" or form.get("refresh_token") != "rt":
                    return self.answer(400, {"error": "invalid_grant"})
                return self.answer(200, {"access_token": "at", "expires_in": 3600})
            if form.get("grant_type") == "authorization_code" and form.get("code") == "the-code" and form.get("code_verifier"):
                return self.answer(200, {"access_token": "at", "refresh_token": "rt", "scope": d.get("scope", SCOPE)})
            return self.answer(400, {"error": "invalid_request"})
        if u.path == "/tokeninfo":   # gcloud's token, read back: its account and scopes
            form = {k: v[0] for k, v in urllib.parse.parse_qs(self.body()).items()}
            if self.command != "POST" or form.get("access_token") != "at":
                return self.answer(400, {"error": "invalid_token"})
            return self.answer(200, {"email": "acct-owner", "scope": d.get("gscope", SCOPE + " openid")})
        if not self.authed():
            return
        p = u.path[len("/drive/v3"):]
        if self.command == "GET" and p == "/drives":
            assert q.get("fields") == "nextPageToken,drives(id,name)", q
            return self.answer(200, {"drives": d["drives"]})
        if self.command == "GET" and p == "/files":
            assert q.get("supportsAllDrives") == "true" and q.get("corpora") == "drive", q
            m = re.fullmatch(r"name = '((?:[^'\\]|\\.)*)' and '([^']+)' in parents and mimeType = '[^']+' and trashed = false",
                             q.get("q", ""))
            assert m, q
            name = re.sub(r"\\(.)", r"\1", m.group(1))
            hits = [{"id": i, "name": f["name"]} for i, f in sorted(d["files"].items())
                    if f["name"] == name and f["parent"] == m.group(2) and not f.get("trashed")]
            return self.answer(200, {"files": hits})
        if self.command == "POST" and p == "/files":
            b = json.loads(self.body())
            assert q.get("supportsAllDrives") == "true" and set(b) == {"name", "mimeType", "parents"}, (q, b)
            fid = f"f{len(d['files']) + 1}"
            d["files"][fid] = {"name": b["name"], "parent": b["parents"][0], "limited": False}
            save(d)
            return self.answer(200, {"id": fid})
        m = re.fullmatch(r"/files/([^/]+)(/permissions)?", p)
        if m and m.group(1) in d["files"]:
            fid = m.group(1)
            if self.command == "PATCH" and not m.group(2):
                b = json.loads(self.body())
                assert b == {"inheritedPermissionsDisabled": True}, b
                d["files"][fid]["limited"] = True
                save(d)
                return self.answer(200, {"id": fid, "inheritedPermissionsDisabled": True})
            if self.command == "GET" and m.group(2):
                assert "permissions(id,type,role,emailAddress,domain,view)" in q.get("fields", ""), q
                return self.answer(200, {"permissions": perms(d, fid)})
            if self.command == "GET":
                assert q.get("fields") == "id,trashed,inheritedPermissionsDisabled", q
                f = d["files"][fid]
                return self.answer(200, {"id": fid, "trashed": bool(f.get("trashed")),
                                         "inheritedPermissionsDisabled": bool(f.get("limited"))})
        return self.answer(404, {"error": {"message": f"stub: no {self.command} {p}"}})

    do_GET = do_POST = do_PATCH = handle_any

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), H)
with open(PORTFILE + ".tmp", "w") as f:
    f.write(str(srv.server_port))
import os  # noqa: E402
os.replace(PORTFILE + ".tmp", PORTFILE)
srv.serve_forever()
