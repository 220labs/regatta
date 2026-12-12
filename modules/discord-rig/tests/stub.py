#!/usr/bin/env python3
"""Strict loopback stand-in for Discord's HTTP API v10 (grown from the design's prototype).

Answers only the six rig routes plus GET /gateway; refuses unknown routes (404), unknown query or body
fields (400), missing `DiscordBot (` User-Agent (403), and missing or wrong `Bot` credentials (401).
All fixture credentials stay under 8 characters; all ids and names are synthetic.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

BOT_CRED = "t-ok"
USR_CRED = "t-usr"
BOT_ID = "900000000000000002"
OWNER_ID = "900000000000000001"
OTHER_OWNER_ID = "900000000000000003"
PSEUDO_ID = "900000000000000009"
DM_ID = "900000000000000010"
OTHER_DM_ID = "900000000000000011"
APP_ID = "900000000000000002"
SEND_FIELDS = {"content", "nonce", "enforce_nonce", "allowed_mentions", "message_reference", "flags"}
RATE_OK = (
    ("X-RateLimit-Limit", "5"),
    ("X-RateLimit-Remaining", "4"),
    ("X-RateLimit-Reset-After", "1.0"),
    ("X-RateLimit-Bucket", "stubbucket"),
)
RATE_429 = (
    ("Retry-After", "2"),
    ("X-RateLimit-Limit", "5"),
    ("X-RateLimit-Remaining", "0"),
    ("X-RateLimit-Reset-After", "1.5"),
    ("X-RateLimit-Bucket", "stubbucket"),
    ("X-RateLimit-Scope", "user"),
)


class StubState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.reset()

    def reset(self) -> None:
        self.bot_cred = BOT_CRED
        self.usr_cred = USR_CRED
        self.bot_user = {"id": BOT_ID, "username": "rigbot_ex", "bot": True}
        self.owner_user = {"id": OWNER_ID, "username": "owner_ex", "flags": 0}
        self.team = False
        self.team_has_owner = True
        self.bot_public = False
        self.mc_toggle = False
        self.owner_changed = False
        self.omit_owner = False
        self.no_dm = False
        self.dm_no_send = False
        self.empty_content = False
        self.limit_after = 0
        self.force_429 = False
        self.retry_after_429: object = 1.5
        self.retry_after_hdr = "2"
        self.redirect_to = ""
        self.echo_cred_on_401 = False
        self.send_mode = "ok"
        self.stall_sec = 3.0
        self.on_send: Any = None  # a case's hook, run as a message send arrives
        # route -> (calls that pass first, the status after them): a 429 or 401 part way through a run
        self.fail_routes: dict[str, tuple[int, int]] = {}
        self.fail_status = 0  # a non-429 failure every reaction meets (a receipt that will not set)
        self.reactions: list[tuple[str, str]] = []
        self.messages: list[dict[str, Any]] = [
            {
                "id": "900000000000001001",
                "type": 0,
                "channel_id": DM_ID,
                "author": self.owner_user,
                "content": "synthetic seed note",
                "timestamp": "2026-12-04T00:00:00.000000+00:00",
                "edited_timestamp": None,
                "attachments": [],
            }
        ]
        self.nonces: dict[str, dict[str, Any]] = {}
        self.route_calls: dict[str, int] = {}
        self.calls: list[dict[str, Any]] = []
        self.stop_event.clear()


def _make_handler(st: StubState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            return

        def say(self, code: int, body: object = None, headers: tuple[tuple[str, str], ...] = ()) -> None:
            raw = b"" if body is None else json.dumps(body).encode("utf-8")
            self.send_response(code)
            if body is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            if raw:
                self.wfile.write(raw)

        def read_json(self) -> Any:
            n = int(self.headers.get("Content-Length") or 0)
            try:
                return json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return None

        def gate(self, method: str, path: str, route: str, body: Any = None) -> tuple[bool, str]:
            ua = self.headers.get("User-Agent", "")
            auth = self.headers.get("Authorization", "")
            with st.lock:
                st.calls.append({"method": method, "path": path, "ua": ua, "auth": auth, "body": body})
                if not ua.startswith("DiscordBot ("):
                    self.say(403, {"message": "blocked: no valid User-Agent", "code": 0})
                    return False, ""
                if route == "/gateway":
                    return True, ""
                m = re.fullmatch(r"Bot (\S+)", auth)
                cred = m.group(1) if m else ""
                if cred not in (st.bot_cred, st.usr_cred):
                    msg = ("401: Unauthorized for %s" % cred) if (st.echo_cred_on_401 and cred) else "401: Unauthorized"
                    self.say(401, {"message": msg, "code": 0})
                    return False, ""
                if st.redirect_to:
                    self.say(302, {"message": "Moved"}, (("Location", st.redirect_to),))
                    return False, ""
                st.route_calls[route] = st.route_calls.get(route, 0) + 1
                if st.force_429 or (st.limit_after and st.route_calls[route] > st.limit_after):
                    hdrs = (("Retry-After", st.retry_after_hdr),) + RATE_429[1:]
                    self.say(429, {"message": "You are being rate limited.", "retry_after": st.retry_after_429, "global": False}, hdrs)
                    return False, ""
                passes, status = st.fail_routes.get(route, (-1, 0))
                if passes >= 0 and st.route_calls[route] > passes:
                    if status == 429:
                        hdrs = (("Retry-After", st.retry_after_hdr),) + RATE_429[1:]
                        self.say(429, {"message": "You are being rate limited.", "retry_after": st.retry_after_429, "global": False}, hdrs)
                    else:
                        self.say(status, {"message": "%d: stub failure" % status, "code": 0})
                    return False, ""
                return True, cred

        def do_GET(self) -> None:
            url = urllib.parse.urlsplit(self.path)
            path = url.path.replace("/api/v10", "", 1)
            q = urllib.parse.parse_qs(url.query)
            ok, cred = self.gate("GET", self.path, re.sub(r"\d{5,}", "{id}", path))
            if not ok:
                return
            with st.lock:
                if path == "/gateway":
                    self.say(200, {"url": "wss://gateway.example.invalid"})
                    return
                if path == "/users/@me":
                    if cred == st.usr_cred:
                        self.say(200, {"id": OWNER_ID, "username": "acct-usr", "bot": False}, RATE_OK)
                    else:
                        self.say(200, st.bot_user, RATE_OK)
                    return
                if path == "/applications/@me":
                    flags = (1 << 19) if st.mc_toggle else 0
                    owner = (
                        None if st.omit_owner else
                        {"id": OTHER_OWNER_ID, "username": "owner_ex", "flags": 0} if st.owner_changed else
                        dict(st.owner_user)
                    )
                    app: dict[str, Any] = {
                        "id": APP_ID, "bot_public": st.bot_public, "flags": flags,
                        "bot": st.bot_user, "team": None, "owner": owner,
                    }
                    if st.team:
                        pseudo = {"id": PSEUDO_ID, "username": "team-example", "flags": 1 << 10}
                        team_obj: dict[str, Any] = {"id": PSEUDO_ID}
                        if st.team_has_owner and owner is not None:
                            team_obj["owner_user_id"] = owner["id"]
                        app.update(owner=pseudo, team=team_obj)
                    self.say(200, app, RATE_OK)
                    return
                m = re.fullmatch(r"/channels/(\d+)/messages", path)
                if m and m.group(1) == DM_ID:
                    if set(q) - {"after", "before", "around", "limit"} or len(set(q) & {"after", "before", "around"}) > 1:
                        self.say(400, {"message": "Invalid Form Body", "code": 50035})
                        return
                    try:
                        lim = int(q.get("limit", ["50"])[0])
                    except ValueError:
                        lim = 0
                    if not 1 <= lim <= 100 or not all(re.fullmatch(r"\d{1,22}", v[0]) for k, v in q.items() if k != "limit"):
                        self.say(400, {"message": "Invalid Form Body", "code": 50035})
                        return
                    rows = sorted(st.messages, key=lambda r: int(r["id"]))
                    if "after" in q:
                        rows = [r for r in rows if int(r["id"]) > int(q["after"][0])][:lim]
                    elif "before" in q:
                        rows = [r for r in rows if int(r["id"]) < int(q["before"][0])][-lim:]
                    else:
                        rows = rows[-lim:]
                    if st.empty_content:
                        rows = [dict(r, content="", attachments=[]) for r in rows]
                    self.say(200, list(reversed(rows)), RATE_OK)
                    return
            self.say(404, {"message": "404: Not Found", "code": 0})

        def do_POST(self) -> None:
            path = urllib.parse.urlsplit(self.path).path.replace("/api/v10", "", 1)
            doc = self.read_json()
            ok, _ = self.gate("POST", self.path, re.sub(r"\d{5,}", "{id}", path), doc)
            if not ok:
                return
            if not isinstance(doc, dict):
                self.say(400, {"message": "Invalid Form Body", "code": 50035})
                return
            if path == "/users/@me/channels":
                if set(doc) != {"recipient_id"}:
                    self.say(400, {"message": "Invalid Form Body", "code": 50035})
                    return
                with st.lock:
                    if st.no_dm or doc["recipient_id"] != st.owner_user["id"]:
                        self.say(403, {"message": "Cannot send messages to this user", "code": 50007})
                        return
                    self.say(200, {"id": DM_ID, "type": 1, "recipients": [st.owner_user]}, RATE_OK)
                    return
            m = re.fullmatch(r"/channels/(\d+)/messages", path)
            if m and m.group(1) == DM_ID:
                with st.lock:
                    mode, no_send, stall, hook = st.send_mode, st.dm_no_send, st.stall_sec, st.on_send
                if hook is not None:
                    hook()
                if no_send:
                    self.say(403, {"message": "Cannot send messages to this user", "code": 50007})
                    return
                if mode == "stall":
                    st.stop_event.wait(stall)
                    return
                if mode == "hang-up":
                    self.close_connection = True
                    return
                if mode == "500":
                    self.say(500, {"message": "500: Internal Server Error", "code": 0})
                    return
                text = doc.get("content")
                nonce = doc.get("nonce")
                if (
                    set(doc) - SEND_FIELDS
                    or not isinstance(text, str)
                    or not 0 < len(text.encode("utf-16-le")) // 2 <= 2000
                    or (nonce is not None and (not isinstance(nonce, (str, int)) or len(str(nonce)) > 25))
                ):
                    self.say(400, {"message": "Invalid Form Body", "code": 50035})
                    return
                with st.lock:
                    if doc.get("enforce_nonce") and nonce is not None and str(nonce) in st.nonces:
                        self.say(200, st.nonces[str(nonce)], RATE_OK)
                        return
                    next_id = str(max(int(r["id"]) for r in st.messages) + 1)
                    ret_text = (text + " [changed]") if mode == "alter-text" else text
                    ret_chan = OTHER_DM_ID if mode == "wrong-channel" else DM_ID
                    ret_auth = st.owner_user if mode == "wrong-author" else st.bot_user
                    row = {
                        "id": next_id, "type": 0, "channel_id": ret_chan, "author": ret_auth,
                        "content": ret_text, "timestamp": "2026-12-04T00:00:00.000000+00:00",
                        "edited_timestamp": None, "attachments": [], "nonce": nonce,
                    }
                    st.messages.append(row)
                    if nonce is not None:
                        st.nonces[str(nonce)] = row
                self.say(200, row, RATE_OK)
                return
            self.say(404, {"message": "404: Not Found", "code": 0})

        def do_PUT(self) -> None:
            raw = urllib.parse.urlsplit(self.path).path.replace("/api/v10", "", 1)
            ok, _ = self.gate("PUT", self.path, "/channels/{id}/messages/{id}/reactions")
            if not ok:
                return
            m = re.fullmatch(r"/channels/(\d+)/messages/(\d+)/reactions/([^/]+)/@me", raw)
            if not m or m.group(1) != DM_ID:
                self.say(404, {"message": "404: Not Found", "code": 0})
                return
            if not re.fullmatch(r"(?:%[0-9A-Fa-f]{2})+", m.group(3)):
                self.say(400, {"message": "Unknown Emoji", "code": 10014})
                return
            with st.lock:
                found = any(r["id"] == m.group(2) for r in st.messages)
                fail = st.fail_status
                if found and not fail:
                    st.reactions.append((m.group(2), urllib.parse.unquote(m.group(3))))
            if not found:
                self.say(404, {"message": "Unknown Message", "code": 10008})
                return
            if fail:
                self.say(fail, {"message": "Missing Permissions", "code": 50013})
                return
            self.say(204, None, RATE_OK)

    return Handler


class StubServer:
    def __init__(self) -> None:
        self.state = StubState()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(self.state))
        self.srv.daemon_threads = True
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)

    @property
    def base(self) -> str:
        return "http://127.0.0.1:%d/api/v10" % self.srv.server_address[1]

    def __enter__(self) -> StubServer:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.state.stop_event.set()
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=5)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", action="store_true")
    ap.add_argument("--empty-content", action="store_true")
    ap.add_argument("--no-dm", action="store_true")
    ap.add_argument("--dm-no-send", action="store_true")
    ap.add_argument("--limit-after", type=int, default=0)
    a = ap.parse_args()
    with StubServer() as s:
        s.state.team = a.team
        s.state.empty_content = a.empty_content
        s.state.no_dm = a.no_dm
        s.state.dm_no_send = a.dm_no_send
        s.state.limit_after = a.limit_after
        print("port %d" % s.srv.server_address[1], flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
