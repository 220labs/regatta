#!/usr/bin/env python3
"""Strict loopback stand-in for Discord's HTTP API v10 (grown from the design's prototype).

Answers only the six rig routes, S8's four (a bot's servers, a server, its channels, the bot as a member)
and a listed channel's messages, plus GET /gateway; refuses unknown routes (404), unknown query or body
fields (400), missing `DiscordBot (` User-Agent (403), missing or wrong `Bot` credentials (401), and a server
or channel the bot cannot see (403, code 50001). All fixture credentials stay under 8 characters; all ids
and names are synthetic.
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
# S8: two servers. The owner's holds a plain channel, one taking followed copies, one hidden from @everyone,
# one opened to the bot's role alone, and a voice channel; another's holds one announcement channel.
G_OWN = "900000000000000100"
G_OTHER = "900000000000000200"
R_BOT = "900000000000000101"
CH_TEXT = "900000000000000110"
CH_COPIES = "900000000000000111"
CH_HIDDEN = "900000000000000112"
CH_ROLE = "900000000000000113"
CH_VOICE = "900000000000000114"
CH_NOHIST = "900000000000000115"  # View Channel, no Read Message History: Discord answers an empty list
CH_OTHER = "900000000000000210"
READS = str((1 << 10) | (1 << 16))  # View Channel and Read Message History
SEND_MESSAGES = 1 << 11
READS_SENDS = str((1 << 10) | SEND_MESSAGES | (1 << 16))
GUILD_NAMES = ("own-guild-name", "other-guild-name")
CHANNEL_NAMES = ("general-chan-name", "copies-chan-name", "hidden-chan-name", "role-chan-name",
                 "voice-chan-name", "other-news-name", "nohist-chan-name")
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
        self.bot_guilds = [G_OWN, G_OTHER]
        self.guilds = guild_fixture()
        self.chan_no_send: set[str] = set()
        self.chan_messages: dict[str, list[dict[str, Any]]] = {cid: [] for cid in CHANNEL_GUILD}
        self.nonces: dict[str, dict[str, Any]] = {}
        self.route_calls: dict[str, int] = {}
        self.calls: list[dict[str, Any]] = []
        self.stop_event.clear()


CHANNEL_GUILD = {CH_TEXT: G_OWN, CH_COPIES: G_OWN, CH_HIDDEN: G_OWN, CH_ROLE: G_OWN, CH_VOICE: G_OWN,
                 CH_NOHIST: G_OWN, CH_OTHER: G_OTHER}


def bot_perms(g: dict[str, Any], ch: dict[str, Any]) -> int:
    """Bot's effective channel permissions: @everyone and the bot's roles, then the overwrites."""
    perms = {r["id"]: int(r["permissions"]) for r in g["roles"]}
    base = perms.get(g["id"], 0)
    for rid in g["member_roles"]:
        base |= perms.get(rid, 0)
    ows = {o["id"]: o for o in ch.get("permission_overwrites") or ()}
    if g["id"] in ows:
        base = (base & ~int(ows[g["id"]]["deny"])) | int(ows[g["id"]]["allow"])
    allow = deny = 0
    for rid in g["member_roles"]:
        if rid in ows:
            allow |= int(ows[rid]["allow"])
            deny |= int(ows[rid]["deny"])
    return (base & ~deny) | allow


def bot_views(g: dict[str, Any], ch: dict[str, Any]) -> bool:
    """Discord's Get Guild Channels leaves out a channel the bot cannot view, so the stand-in does too."""
    return bool(bot_perms(g, ch) & (1 << 10))


def guild_fixture() -> dict[str, dict[str, Any]]:
    deny_all = {"id": G_OWN, "type": 0, "allow": "0", "deny": str(1 << 10)}
    chans = [
        {"id": CH_TEXT, "type": 0, "name": CHANNEL_NAMES[0], "permission_overwrites": []},
        {"id": CH_COPIES, "type": 0, "name": CHANNEL_NAMES[1], "permission_overwrites": []},
        {"id": CH_HIDDEN, "type": 0, "name": CHANNEL_NAMES[2], "permission_overwrites": [deny_all]},
        {"id": CH_ROLE, "type": 0, "name": CHANNEL_NAMES[3], "permission_overwrites": [
            deny_all, {"id": R_BOT, "type": 0, "allow": str(1 << 10), "deny": "0"}]},
        {"id": CH_VOICE, "type": 2, "name": CHANNEL_NAMES[4], "permission_overwrites": []},
        {"id": CH_NOHIST, "type": 0, "name": CHANNEL_NAMES[6], "permission_overwrites": [
            {"id": G_OWN, "type": 0, "allow": "0", "deny": str(1 << 16)}]},
    ]
    return {
        G_OWN: {"id": G_OWN, "name": GUILD_NAMES[0], "owner_id": OWNER_ID, "member_roles": [R_BOT],
                "roles": [{"id": G_OWN, "name": "@everyone", "permissions": READS_SENDS},
                          {"id": R_BOT, "name": "rigbot-role", "permissions": "0"}],
                "channels": chans},
        G_OTHER: {"id": G_OTHER, "name": GUILD_NAMES[1], "owner_id": OTHER_OWNER_ID, "member_roles": [],
                  "roles": [{"id": G_OTHER, "name": "@everyone", "permissions": READS_SENDS}],
                  "channels": [{"id": CH_OTHER, "type": 5, "name": CHANNEL_NAMES[5], "permission_overwrites": []}]},
    }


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
                if self.guild_routes(path, q):
                    return
                m = re.fullmatch(r"/channels/(\d+)/messages", path)
                if m and m.group(1) in CHANNEL_GUILD:
                    gid = CHANNEL_GUILD[m.group(1)]
                    if gid not in st.bot_guilds or m.group(1) == CH_HIDDEN:
                        self.say(403, {"message": "Missing Access", "code": 50001})
                        return
                    if not self.page_query(q):
                        return
                    if m.group(1) == CH_NOHIST:  # no Read Message History: no refusal, an empty list
                        self.say(200, [], RATE_OK)
                        return
                    rows = self.page_rows(st.chan_messages[m.group(1)], q)
                    if not st.mc_toggle:  # a server channel's words need the toggle; a DM's do not
                        rows = [dict(r, content="", embeds=[], attachments=[],
                                     message_snapshots=[{"message": dict(x["message"], content="")}
                                                        for x in r.get("message_snapshots") or ()])
                                for r in rows]
                    self.say(200, list(reversed(rows)), RATE_OK)
                    return
                if m and m.group(1) == DM_ID:
                    if not self.page_query(q):
                        return
                    rows = self.page_rows(st.messages, q)
                    if not st.mc_toggle:  # a real bot, 2026-12-13 (S1's probe): a forward's snapshot reads empty with the toggle off
                        rows = [dict(r, message_snapshots=[{"message": dict(x["message"], content="")}
                                                           for x in r.get("message_snapshots") or ()])
                                for r in rows]
                    if st.empty_content:
                        rows = [dict(r, content="", attachments=[]) for r in rows]
                    self.say(200, list(reversed(rows)), RATE_OK)
                    return
            self.say(404, {"message": "404: Not Found", "code": 0})

        def page_query(self, q: dict[str, list[str]]) -> bool:
            if set(q) - {"after", "before", "around", "limit"} or len(set(q) & {"after", "before", "around"}) > 1:
                self.say(400, {"message": "Invalid Form Body", "code": 50035})
                return False
            try:
                lim = int(q.get("limit", ["50"])[0])
            except ValueError:
                lim = 0
            if not 1 <= lim <= 100 or not all(re.fullmatch(r"\d{1,22}", v[0]) for k, v in q.items() if k != "limit"):
                self.say(400, {"message": "Invalid Form Body", "code": 50035})
                return False
            return True

        def page_rows(self, msgs: list[dict[str, Any]], q: dict[str, list[str]]) -> list[dict[str, Any]]:
            lim = int(q.get("limit", ["50"])[0])
            rows = sorted(msgs, key=lambda r: int(r["id"]))
            if "after" in q:
                return [r for r in rows if int(r["id"]) > int(q["after"][0])][:lim]
            if "before" in q:
                return [r for r in rows if int(r["id"]) < int(q["before"][0])][-lim:]
            return rows[-lim:]

        def guild_routes(self, path: str, q: dict[str, list[str]]) -> bool:
            """S8's four routes; True once answered."""
            if path == "/users/@me/guilds":
                if set(q) - {"limit", "after", "before", "with_counts"}:
                    self.say(400, {"message": "Invalid Form Body", "code": 50035})
                    return True
                lim = int(q.get("limit", ["200"])[0])
                ids = sorted(st.bot_guilds, key=int)
                if "after" in q:
                    ids = [g for g in ids if int(g) > int(q["after"][0])]
                self.say(200, [{"id": g, "name": st.guilds[g]["name"], "owner": False, "permissions": READS,
                                "features": []} for g in ids[:lim]], RATE_OK)
                return True
            m = re.fullmatch(r"/guilds/(\d+)(/channels|/members/(\d+))?", path)
            if not m:
                return False
            if q:
                self.say(400, {"message": "Invalid Form Body", "code": 50035})
                return True
            gid = m.group(1)
            if gid not in st.bot_guilds or gid not in st.guilds:
                self.say(403, {"message": "Missing Access", "code": 50001})
                return True
            g = st.guilds[gid]
            if m.group(2) is None:
                self.say(200, {"id": gid, "name": g["name"], "owner_id": g["owner_id"], "roles": g["roles"]}, RATE_OK)
            elif m.group(2) == "/channels":
                self.say(200, [dict(c, guild_id=gid) for c in g["channels"] if bot_views(g, c)], RATE_OK)
            elif m.group(3) == BOT_ID:
                self.say(200, {"user": st.bot_user, "roles": list(g["member_roles"]),
                               "joined_at": "2026-12-05T00:00:00.000000+00:00"}, RATE_OK)
            else:
                self.say(404, {"message": "Unknown Member", "code": 10007})
            return True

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
            if m and (m.group(1) == DM_ID or m.group(1) in CHANNEL_GUILD):
                self._post_message(m.group(1), doc)
                return
            self.say(404, {"message": "404: Not Found", "code": 0})

        def _post_message(self, cid: str, doc: dict[str, Any]) -> None:
            with st.lock:
                mode, no_send, stall, hook = st.send_mode, st.dm_no_send, st.stall_sec, st.on_send
                chan_err: tuple[int, dict[str, Any]] | None = None
                if cid != DM_ID:
                    gid = CHANNEL_GUILD[cid]
                    g = st.guilds.get(gid)
                    ch = next((c for c in (g["channels"] if g else ()) if c["id"] == cid), None)
                    if gid not in st.bot_guilds or cid == CH_HIDDEN or g is None or ch is None:
                        chan_err = (403, {"message": "Missing Access", "code": 50001})
                    elif ch.get("type") not in (0, 5):
                        chan_err = (400, {"message": "Cannot execute action on this channel type", "code": 50024})
                    elif cid in st.chan_no_send or not (bot_perms(g, ch) & SEND_MESSAGES):
                        chan_err = (403, {"message": "Missing Permissions", "code": 50013})
            if hook is not None:
                hook()
            if cid == DM_ID and no_send:
                self.say(403, {"message": "Cannot send messages to this user", "code": 50007})
                return
            if chan_err is not None:
                self.say(chan_err[0], chan_err[1])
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
                rows = st.messages if cid == DM_ID else st.chan_messages[cid]
                next_id = str(max([int(r["id"]) for r in rows] or [900000000000001000]) + 1)
                ret_text = (text + " [changed]") if mode == "alter-text" else text
                wrong_cid = OTHER_DM_ID if cid == DM_ID else (CH_COPIES if cid != CH_COPIES else CH_TEXT)
                ret_chan = wrong_cid if mode == "wrong-channel" else cid
                ret_auth = st.owner_user if mode == "wrong-author" else st.bot_user
                row = {
                    "id": next_id, "type": 0, "channel_id": ret_chan, "author": ret_auth,
                    "content": ret_text, "timestamp": "2026-12-04T00:00:00.000000+00:00",
                    "edited_timestamp": None, "attachments": [], "nonce": nonce,
                }
                rows.append(row)
                if nonce is not None:
                    st.nonces[str(nonce)] = row
            self.say(200, row, RATE_OK)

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
