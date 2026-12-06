#!/usr/bin/env python3
"""telegram-rig's bot road on a stub Bot API: nothing real, no network past this machine's loopback.

Every case runs the tool as a process against a scratch config, state and inbox, and a Bot API stub served on
127.0.0.1 in this process. The stub refuses a method or a parameter the Bot API reference lacks (the real API
ignores an unknown parameter; the stub is stricter, so a misspelt field fails here), answers 409 to getUpdates
while a webhook is set, and keeps Telegram's confirmation rule: a getUpdates with an offset drops every update
below it. The updates come from fixtures/updates.json (synthetic: small invented ids, names that are roles).
`bot set` is typed on a pseudo-terminal, so its no-echo read is proved by what the terminal shows. Runs on macOS
and Linux.
"""
import json
import os
import pty
import re
import select
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "bin" / "telegram-rig"
FIXTURE = HERE / "fixtures" / "updates.json"
TK = "5:Zq_x"        # the stub's bot credential: synthetic, and short of the publish gate's 8 characters
OTHER_TK = "6:Wv_y"  # a credential the stub does not know
OWNER = 1001
STRANGER = 2002
BOT_ID = 5
FIXTURE_T0 = 1795600000  # the fixture's first message date: every date is loaded relative to it

failed = 0
passed = 0
seen_text = []  # every output of every run: the credential must be in none of them


def check(label, got, want):
    global failed, passed
    if got == want:
        passed += 1
        print("ok    %s" % label)
    else:
        failed += 1
        print("FAIL  %s: expected [%s] got [%s]" % (label, want, got))


def contains(label, text, part, present=True):
    check(label, part in text, present)


# ---------------------------------------------------------------- the stub Bot API

# The parameters the Bot API reference (10.5) lists for each method the rig calls; any other is refused.
PARAMS = {
    "getMe": set(),
    "getWebhookInfo": set(),
    "getUpdates": {"offset", "limit", "timeout", "allowed_updates"},
    "sendMessage": {"business_connection_id", "chat_id", "message_thread_id", "direct_messages_topic_id", "text",
                    "parse_mode", "entities", "link_preview_options", "disable_notification", "protect_content",
                    "allow_paid_broadcast", "message_effect_id", "suggested_post_parameters", "reply_parameters",
                    "reply_markup"},
    "setMessageReaction": {"chat_id", "message_id", "reaction", "is_big"},
}
REQUIRED = {"sendMessage": {"chat_id", "text"}, "setMessageReaction": {"chat_id", "message_id"}}
UPDATE_TYPES = {"message", "edited_message", "channel_post", "edited_channel_post", "business_connection",
                "business_message", "edited_business_message", "deleted_business_messages", "message_reaction",
                "message_reaction_count", "inline_query", "chosen_inline_result", "callback_query", "shipping_query",
                "pre_checkout_query", "purchased_paid_media", "poll", "poll_answer", "my_chat_member", "chat_member",
                "chat_join_request", "chat_boost", "removed_chat_boost"}


class Stub:
    def __init__(self):
        self.reset()

    def reset(self):
        self.updates = []
        self.dropped = []  # update ids confirmed away, in order
        self.webhook = ""
        self.calls = []
        self.send_mode = "ok"
        self.react_mode = "ok"
        self.me_mode = "ok"
        self.overlaps = 0  # getUpdates answered 409 "terminated by other getUpdates request" this many times first
        self.next_id = 900
        self.lock = threading.Lock()

    def load_fixture(self):
        """The fixture's updates, their dates moved to the hour before now: `ideas` forgets a filed message 48 h
        after its date, so fixed dates would turn the suite red two days after they were written."""
        self.updates = json.loads(FIXTURE.read_text(encoding="utf-8"))["result"]
        shift = self.shift = int(time.time()) - 3600 - FIXTURE_T0
        for u in self.updates:
            for m in (u.get("message"), u.get("edited_message")):
                for d in (m, (m or {}).get("forward_origin")):
                    for k in ("date", "edit_date"):
                        if isinstance(d, dict) and k in d:
                            d[k] += shift

    def of(self, method):
        return [p for m, p in self.calls if m == method]

    def answer(self, method, params):
        """(status, body) or None to hang up."""
        if method not in PARAMS:
            return 404, {"ok": False, "error_code": 404, "description": "Not Found"}
        extra = set(params) - PARAMS[method]
        if extra:
            return 400, {"ok": False, "error_code": 400,
                         "description": "stub: %s is not a parameter of %s" % (", ".join(sorted(extra)), method)}
        missing = REQUIRED.get(method, set()) - set(params)
        if missing:
            return 400, {"ok": False, "error_code": 400,
                         "description": "Bad Request: %s is empty" % ", ".join(sorted(missing))}
        self.calls.append((method, params))
        if method == "getMe":
            if self.me_mode == "say-token":
                return 401, {"ok": False, "error_code": 401, "description": "Unauthorized for bot%s" % TK}
            return 200, {"ok": True, "result": {"id": BOT_ID, "is_bot": True, "first_name": "Rig",
                                                "username": "rig_bot"}}
        if method == "getWebhookInfo":
            pending = len(self.updates)
            return 200, {"ok": True, "result": {"url": self.webhook, "has_custom_certificate": False,
                                                "pending_update_count": pending}}
        if method == "getUpdates":
            if self.webhook:
                return 409, {"ok": False, "error_code": 409, "description": "Conflict: can't use getUpdates method "
                             "while webhook is active; use deleteWebhook to delete the webhook first"}
            if self.overlaps:
                self.overlaps -= 1
                return 409, {"ok": False, "error_code": 409,
                             "description": "Conflict: terminated by other getUpdates request; make sure that only one "
                             "bot instance is running"}
            kinds = params.get("allowed_updates")
            if kinds is not None and (not isinstance(kinds, list) or set(kinds) - UPDATE_TYPES):
                return 400, {"ok": False, "error_code": 400, "description": "stub: allowed_updates names no update type"}
            # Telegram's rule: an offset confirms every update it holds below it; a negative one keeps only the last
            # -offset and forgets the rest. A later update is never confirmed by an earlier call, whatever its id
            # (after a week with no updates the next id is random, so it may be lower).
            if "offset" in params:
                off = params["offset"]
                if not isinstance(off, int):
                    return 400, {"ok": False, "error_code": 400, "description": "stub: offset is not an integer"}
                keep = self.updates[off:] if off < 0 else [u for u in self.updates if u["update_id"] >= off]
                self.dropped += [u["update_id"] for u in self.updates if u not in keep]
                self.updates = keep
            return 200, {"ok": True, "result": self.updates[: int(params.get("limit", 100))]}
        if method == "sendMessage":
            if self.send_mode == "hang-up":
                return None
            if self.send_mode == "500":
                return 500, {"ok": False, "error_code": 500, "description": "Internal Server Error"}
            if self.send_mode == "403":
                return 403, {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
            if self.send_mode == "429":
                return 429, {"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 7",
                             "parameters": {"retry_after": 7}}
            if not isinstance(params["text"], str) or not 1 <= len(params["text"].encode("utf-16-le")) // 2 <= 4096:
                return 400, {"ok": False, "error_code": 400, "description": "Bad Request: message is too long"}
            # cleaned as the real server's tdlib does (clean_input_string, then the trim), written apart from the tool's
            text = "".join(" " if (ord(c) < 32 and c not in "\n\r") else c for c in params["text"]
                           if c != "\r" and not 0x2028 <= ord(c) <= 0x202E and c not in "\u030a\u0333\u033f")
            # replace_offending_characters: in a run of LRM/RLM marks every mark but the last becomes U+200C
            text = "".join("\u200c" if c in "\u200e\u200f" and i + 1 < len(text) and text[i + 1] in "\u200e\u200f"
                           else c for i, c in enumerate(text)).strip()
            text += " (edited)" if self.send_mode == "other-text" else ""
            self.next_id += 1
            return 200, {"ok": True, "result": {"message_id": self.next_id, "date": int(time.time()),
                                                "from": {"id": BOT_ID, "is_bot": True, "first_name": "Rig"},
                                                "chat": {"id": params["chat_id"], "type": "private"}, "text": text}}
        if method == "setMessageReaction":
            r = params.get("reaction")
            if not (isinstance(r, list) and all(isinstance(x, dict) and x.get("type") == "emoji"
                                                and isinstance(x.get("emoji"), str) for x in r)):
                return 400, {"ok": False, "error_code": 400, "description": "stub: reaction is not a ReactionType list"}
            if self.react_mode == "fail":
                return 400, {"ok": False, "error_code": 400, "description": "Bad Request: REACTION_INVALID"}
            return 200, {"ok": True, "result": True}
        return 404, {"ok": False, "error_code": 404, "description": "Not Found"}


STUB = Stub()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        m = re.fullmatch(r"/bot([^/]+)/(\w+)", self.path)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not m:
            return self.reply(404, {"ok": False, "error_code": 404, "description": "Not Found"})
        if m.group(1) != TK:
            return self.reply(401, {"ok": False, "error_code": 401, "description": "Unauthorized"})
        if (self.headers.get("Content-Type") or "").split(";")[0] != "application/json":
            return self.reply(400, {"ok": False, "error_code": 400, "description": "stub: the body is not JSON"})
        try:
            params = json.loads(raw or b"{}")
        except ValueError:
            return self.reply(400, {"ok": False, "error_code": 400, "description": "stub: the body is not JSON"})
        with STUB.lock:
            got = STUB.answer(m.group(2), params)
        if got is None:
            self.close_connection = True
            return None  # no status line at all: the client's read fails
        return self.reply(*got)

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


# ---------------------------------------------------------------- running the tool


def clean_env(T: Path, base: str) -> dict:
    drop = ("TELEGRAM_RIG_", "REGATTA_", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(drop) and k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
    env.update({"REGATTA_CONFIG": str(T / "config"), "REGATTA_STATE": str(T / "state"), "HOME": str(T / "home"),
                "TELEGRAM_RIG_BOT_API": base, "TELEGRAM_RIG_HOST": "alpha", "TELEGRAM_RIG_POLL": "0.1",
                "TELEGRAM_RIG_TIMEOUT": "5", "TZ": "UTC", "NO_PROXY": "127.0.0.1,localhost"})
    return env


def write_bot(T: Path, doc: dict, mode=0o600):
    p = T / "config" / "telegram-rig" / "bot.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists() or p.is_symlink():
        p.unlink()
    p.write_text(json.dumps(doc))
    os.chmod(p, mode)
    return p


def write_config(T: Path, doc: dict):
    p = T / "config" / "telegram-rig" / "config.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc))


def main():
    T = Path(tempfile.mkdtemp(prefix="telegram-rig-"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        (T / "home").mkdir()
        run_cases(T, "http://127.0.0.1:%d" % server.server_address[1])
    finally:
        server.shutdown()
        shutil.rmtree(T, ignore_errors=True)
    print("%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


def run_cases(T: Path, base: str):
    env = clean_env(T, base)

    def run(*args, **extra):
        e = dict(env)
        e.update(extra)
        r = subprocess.run([sys.executable, str(TOOL)] + list(args), capture_output=True, text=True, env=e,
                           stdin=subprocess.DEVNULL, timeout=60)
        seen_text.extend([r.stdout, r.stderr])
        return r.returncode, r.stdout, r.stderr

    def typed(args, text, **extra):
        """The tool on a pseudo-terminal: `text` typed once the prompt shows; what the screen showed comes back."""
        e = dict(env)
        e.update(extra)
        master, slave = pty.openpty()
        p = subprocess.Popen([sys.executable, str(TOOL)] + list(args), stdin=slave, stderr=slave,
                             stdout=subprocess.PIPE, env=e, start_new_session=True)
        os.close(slave)
        screen = b""

        def drain(wait):
            nonlocal screen
            while True:
                r, _, _ = select.select([master], [], [], wait)
                if not r:
                    return
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    return
                if not chunk:
                    return
                screen += chunk
        deadline = time.time() + 15
        while b"not shown" not in screen and p.poll() is None and time.time() < deadline:
            drain(0.1)
        if b"not shown" in screen:  # only past the prompt: a refusal before it never gets the text to echo
            try:
                os.write(master, text.encode() + b"\n")
            except OSError:
                pass
        # read the screen while the tool lives: macOS drops what nobody read once its last terminal fd closes
        deadline = time.time() + 30
        while p.poll() is None and time.time() < deadline:
            drain(0.05)
        drain(0.2)
        out = p.communicate(timeout=30)[0].decode()
        os.close(master)
        shown = screen.decode(errors="replace")
        seen_text.extend([out, shown])
        return p.returncode, out, shown

    cfg = T / "config" / "telegram-rig"
    bot_json = cfg / "bot.json"
    inbox = T / "inbox"
    inbox.mkdir()
    state = T / "state" / "telegram-rig" / "ideas.json"

    # T1 — check with no token: not ready, and it says where the owner puts one
    rc, out, _ = run("check")
    check("T1 check without a token exits 1", rc, 1)
    contains("T1 the token absent", out, "FAIL  the bot token: absent")

    # T2 — bot set is the owner's, on a terminal: no terminal, or an unattended marker, refuses before any prompt
    rc, _, err = run("bot", "set")
    check("T2 bot set off a terminal refused", (rc, "terminal only" in err), (2, True))
    rc, _, shown = typed(["bot", "set"], TK, CLAUDE_UNATTENDED="1")
    check("T2 bot set under CLAUDE_UNATTENDED refused", (rc, "CLAUDE_UNATTENDED=1" in shown, "not shown" in shown),
          (2, True, False))
    rc, _, shown = typed(["bot", "set"], TK, REGATTA_UNATTENDED="1")
    check("T2 bot set under REGATTA_UNATTENDED refused", rc, 2)
    check("T2 nothing saved", bot_json.exists(), False)

    # T3 — bot set on a terminal: the token typed is never echoed, Telegram vouches for it, the file is 0600
    STUB.reset()
    rc, out, shown = typed(["bot", "set"], TK)
    check("T3 bot set exits 0", rc, 0)
    contains("T3 the prompt shown", shown, "token from BotFather")
    contains("T3 the token never echoed", shown, TK, present=False)
    contains("T3 the bot named", out, "@rig_bot's token")
    check("T3 the file is mode 600", stat.S_IMODE(os.stat(bot_json).st_mode), 0o600)
    doc = json.loads(bot_json.read_text())
    check("T3 the file holds the token and the bot", (doc["token"] == TK, doc["bot_id"], "owner" in doc), (True, BOT_ID, False))
    check("T3 getMe vouched first", [m for m, _ in STUB.calls], ["getMe"])
    rc, _, shown = typed(["bot", "set"], "not a token")
    check("T3 a wrong shape refused", (rc, "shape" in shown), (2, True))
    rc, _, shown = typed(["bot", "set"], OTHER_TK)
    check("T3 a token Telegram refuses saves nothing", (rc, "401" in shown, json.loads(bot_json.read_text())["token"] == TK),
          (2, True, True))

    # T4 — check with a token and no pairing: Telegram answers, the webhook is clear, the pairing is owed
    STUB.reset()
    STUB.load_fixture()
    rc, out, _ = run("check")
    check("T4 check unpaired exits 1", rc, 1)
    contains("T4 the token present", out, "ok    the bot token: present (mode 600)")
    contains("T4 the bot answers", out, "ok    the bot: @rig_bot answers")
    contains("T4 the updates waiting", out, "8 updates waiting")
    contains("T4 the pairing owed", out, "FAIL  the pairing: none yet")

    # T5 — the credential file's custody: a looser mode or a link refuses, and no verb uses it
    write_bot(T, {"token": TK, "bot_id": BOT_ID, "bot_username": "rig_bot", "owner": OWNER}, mode=0o644)
    rc, out, _ = run("check")
    check("T5 a 644 file fails check", (rc, "mode 644, looser than 600" in out), (1, True))
    rc, _, err = run("send", "--self", "hi")
    check("T5 a 644 file refuses send", (rc, "looser than 600" in err), (2, True))
    os.chmod(bot_json, 0o600)
    real = T / "elsewhere.json"
    shutil.move(str(bot_json), str(real))
    bot_json.symlink_to(real)
    rc, _, err = run("send", "--self", "hi")
    check("T5 a link refuses", (rc, "a link" in err), (2, True))
    bot_json.unlink()
    shutil.move(str(real), str(bot_json))
    bot_json.write_text("{not json " + TK)
    rc, _, err = run("send", "--self", "hi")
    check("T5 a torn file refuses, its text unquoted", (rc, "does not read as JSON" in err, TK in err), (2, True, False))

    # T6 — bot pair: the start that carries the printed nonce, in the private chat, pairs that account
    write_bot(T, {"token": TK, "bot_id": BOT_ID, "bot_username": "rig_bot"})
    rc, _, err = run("bot", "pair", "--wait", "1", CLAUDE_UNATTENDED="1")
    check("T6 bot pair under an unattended marker refused", (rc, "owner's" in err), (2, True))
    rc, _, err = run("bot", "pair", "--wait", "1", AUTOFINISH_CALLER_UNATTENDED="1")
    check("T6 bot pair for an unattended caller refused", rc, 2)
    STUB.reset()
    STUB.load_fixture()
    p = subprocess.Popen([sys.executable, str(TOOL), "bot", "pair", "--wait", "20"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, env=env, stdin=subprocess.DEVNULL)
    first = p.stdout.readline()
    m = re.search(r"https://t\.me/rig_bot\?start=([0-9a-f]{16})\b", first)
    check("T6 a t.me link with a nonce", bool(m), True)
    nonce = m.group(1) if m else "x"
    with STUB.lock:
        STUB.updates += [
            {"update_id": 6001, "message": {"message_id": 30, "date": 1795700000, "text": "/start " + nonce,
                                            "from": {"id": STRANGER, "is_bot": False, "first_name": "Stranger"},
                                            "chat": {"id": -4004, "type": "group", "title": "A group"}}},
            {"update_id": 6002, "message": {"message_id": 31, "date": 1795700001, "text": "/start 0000",
                                            "from": {"id": STRANGER, "is_bot": False, "first_name": "Stranger"},
                                            "chat": {"id": STRANGER, "type": "private", "first_name": "Stranger"}}},
            {"update_id": 6003, "message": {"message_id": 32, "date": 1795700002, "text": "/start " + nonce,
                                            "from": {"id": OWNER, "is_bot": False, "first_name": "Owner"},
                                            "chat": {"id": OWNER, "type": "private", "first_name": "Owner"}}},
        ]
    out, err = p.communicate(timeout=30)
    seen_text.extend([first, out, err])
    check("T6 bot pair exits 0", p.returncode, 0)
    contains("T6 says paired", out, "paired: the account that started @rig_bot")
    contains("T6 says where the paired bot.json goes", out, "to the intake host")
    doc = json.loads(bot_json.read_text())
    check("T6 the private start's account is the owner", doc.get("owner"), OWNER)
    check("T6 the token kept, mode 600", (doc["token"] == TK, stat.S_IMODE(os.stat(bot_json).st_mode)), (True, 0o600))
    polls = STUB.of("getUpdates")
    check("T6 the polls confirmed nothing (no offset)", (len(polls) > 0, any("offset" in q for q in polls)), (True, False))
    check("T6 nothing confirmed at the stub", STUB.dropped, [])
    rc, _, err = run("bot", "pair", "--wait", "1")
    check("T6 a paired bot refuses a second pairing", (rc, "--replace" in err), (2, True))
    rc, out, err = run("bot", "pair", "--wait", "1", "--replace")
    check("T6 a pairing nobody starts times out", (rc, "nothing paired" in err), (2, True))
    check("T6 the old owner stays", json.loads(bot_json.read_text()).get("owner"), OWNER)
    STUB.reset()
    STUB.overlaps = 1  # an `ideas` run's poll ended this one: the pairing polls again
    rc, out, err = run("bot", "pair", "--wait", "1", "--replace")
    check("T6 a poll another poll ended is polled again, not a refusal",
          (rc, "nothing paired" in err, "pairing's poll" in err, len(STUB.of("getUpdates")) > 1), (2, True, False, True))
    rc, out, err = run("bot", "pair", "--wait", "1", "--replace", TELEGRAM_RIG_POLL="abc")
    check("T6 a TELEGRAM_RIG_POLL that is no number refused before the link",
          (rc, "TELEGRAM_RIG_POLL must be" in err, "t.me" in out, "Traceback" in err), (2, True, False, False))
    write_config(T, {"ideas": {"inbox": str(inbox), "host": "beta"}})
    rc, out, err = run("bot", "pair", "--wait", "1", "--replace")
    check("T6 --replace off the intake host refused: it would drop the new owner's ideas",
          (rc, "runs on beta" in err, "t.me" in out), (2, True, False))
    (cfg / "config.json").unlink()

    # T7 — send --self: from the bot to the owner, proved by the Message Telegram returns
    STUB.reset()
    rc, out, _ = run("send", "--self", "the build is green", "--dry-run")
    check("T7 dry run says who and how much", (rc, "would send to yourself, 18 characters, as @rig_bot" in out), (0, True))
    check("T7 dry run calls nothing", STUB.calls, [])
    rc, out, _ = run("send", "--self", "  the build is green \n")
    check("T7 send proved", (rc, "proved by Telegram's copy (message 901)" in out), (0, True))
    sent = STUB.of("sendMessage")
    check("T7 to the owner, the text trimmed, no parse_mode", sent, [{"chat_id": OWNER, "text": "the build is green"}])
    STUB.reset()
    rc, out, _ = run("send", "--self", "col1\tcol2\r\nend\u2028 \x1b[0m")
    check("T7 a tab, a CR, a line separator and an escape sent as Telegram keeps them, and proved",
          (rc, "proved by Telegram's copy" in out, STUB.of("sendMessage")),
          (0, True, [{"chat_id": OWNER, "text": "col1 col2\nend  [0m"}]))
    STUB.reset()
    rc, out, _ = run("send", "--self", "a\u200f\u200fb")
    check("T7 a run of RTL marks sent as Telegram keeps it, and proved",
          (rc, "proved by Telegram's copy" in out, STUB.of("sendMessage")),
          (0, True, [{"chat_id": OWNER, "text": "a\u200c\u200fb"}]))
    rc, _, err = run("send", "--self", "hi", TELEGRAM_RIG_TIMEOUT="0")
    check("T7 a TELEGRAM_RIG_TIMEOUT of 0 refused, nothing sent", (rc, "above 0" in err), (2, True))
    rc, _, err = run("send", "--self", "hi", TELEGRAM_RIG_TIMEOUT="abc")
    check("T7 a TELEGRAM_RIG_TIMEOUT that is no number refused, no traceback",
          (rc, "TELEGRAM_RIG_TIMEOUT must be a number" in err, "Traceback" in err), (2, True, False))
    rc, out, _ = run("send", "--self", "from a job", CLAUDE_UNATTENDED="1", REGATTA_UNATTENDED="1")
    check("T7 send --self runs unattended", rc, 0)
    wide = "\U0001F600" * 2049  # 2,049 characters, 4,098 UTF-16 units: over the cap Telegram counts in
    STUB.reset()
    rc, _, err = run("send", "--self", wide)
    check("T7 over 4,096 UTF-16 units refused, never split", (rc, "over Telegram's 4096" in err, STUB.calls), (2, True, []))
    rc, out, _ = run("send", "--self", "x" * 4096)
    check("T7 exactly 4,096 sends", rc, 0)
    for mode, want, word in (("other-text", 3, "not this text"), ("500", 3, "may have gone"),
                             ("hang-up", 3, "did not arrive"), ("403", 2, "blocked"), ("429", 2, "wait 7s")):
        STUB.send_mode = mode
        rc, out, err = run("send", "--self", "hello")
        check("T7 a %s answer exits %d" % (mode, want), (rc, word in out + err), (want, True))
    STUB.send_mode = "ok"
    rc, _, err = run("send", "--to", "Ada", "hi")
    check("T7 --to refused: the user road is not built", (rc, "user road" in err), (2, True))
    rc, _, err = run("send", "--self", "   ")
    check("T7 empty text refused", rc, 2)
    write_bot(T, {"token": TK, "bot_id": BOT_ID, "bot_username": "rig_bot"})
    rc, _, err = run("send", "--self", "hi")
    check("T7 an unpaired bot refuses", (rc, "not paired" in err), (2, True))
    write_bot(T, {"token": TK, "bot_id": BOT_ID, "bot_username": "rig_bot", "owner": OWNER})

    # T6b — a backlog past one page hides the start: the refusal says so, and --skip-backlog confirms it away first
    def update(uid, mid, text, sender=OWNER, chat=None, date=None):
        date = int(time.time()) - 60 if date is None else date
        who = {"id": sender, "is_bot": False, "first_name": "Owner" if sender == OWNER else "Stranger"}
        return {"update_id": uid, "message": {"message_id": mid, "date": date, "text": text, "from": who,
                                              "chat": chat or {"id": sender, "type": "private", "first_name": who["first_name"]}}}
    STUB.reset()
    STUB.updates = [update(8000 + i, i + 1, "hello bot", sender=STRANGER) for i in range(150)]
    rc, _, err = run("bot", "pair", "--wait", "1", "--replace")
    check("T6b a full page with no start names the backlog", (rc, "--skip-backlog" in err), (2, True))
    rc, _, err = run("bot", "pair", "--wait", "1", "--replace", "--skip-backlog")
    check("T6b --skip-backlog refused while an owner is paired: their ideas may be in it",
          (rc, "ideas` first" in err, len(STUB.dropped)), (2, True, 0))
    write_bot(T, {"token": TK, "bot_id": BOT_ID, "bot_username": "rig_bot"})
    p = subprocess.Popen([sys.executable, str(TOOL), "bot", "pair", "--wait", "20", "--skip-backlog"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, stdin=subprocess.DEVNULL)
    lines = [p.stdout.readline(), p.stdout.readline()]
    m = re.search(r"start=([0-9a-f]{16})\b", lines[1])
    check("T6b the backlog skipped before the link", ("backlog is skipped" in lines[0], len(STUB.dropped), STUB.updates),
          (True, 150, []))
    with STUB.lock:
        STUB.updates.append(update(9000, 500, "/start " + (m.group(1) if m else "x")))
    out, err = p.communicate(timeout=30)
    seen_text.extend(lines + [out, err])
    check("T6b paired past the skipped backlog", (p.returncode, json.loads(bot_json.read_text()).get("owner")), (0, OWNER))

    # T8 — ideas: only the owner's own text in the private chat is filed, a note per message, a receipt on each
    STUB.reset()
    STUB.load_fixture()
    rc, _, err = run("ideas")
    check("T8 no inbox in the config refused", (rc, "ideas.inbox" in err), (2, True))
    write_config(T, {"ideas": {"inbox": str(inbox), "host": "beta"}})
    rc, _, err = run("ideas")
    check("T8 another host's intake refused", (rc, "runs on beta" in err, STUB.calls), (2, True, []))
    for bad in (0, "", "-", False):  # present but naming no host: narrows to none, never to every host
        write_config(T, {"ideas": {"inbox": str(inbox), "host": bad}})
        rc, _, err = run("ideas")
        check("T8 an ideas.host of %r refused" % (bad,), (rc, "names no host" in err, STUB.calls), (2, True, []))
        rc, out, _ = run("check")
        check("T8 …and failed by check alike: %r" % (bad,), (rc, "names no host" in out), (1, True))
        STUB.calls.clear()  # check's own getMe; the fixture's updates stay for the cases after
    write_config(T, {"ideas": {"inbox": "~acct-nobody/inbox", "host": "alpha"}})
    rc, out, err = run("ideas")
    check("T8 an inbox that does not expand refused", (rc, "does not expand" in err, "Traceback" in err), (2, True, False))
    rc, out, err = run("check")
    check("T8 check fails it, no traceback", (rc, "does not expand" in out, "Traceback" in err), (1, True, False))
    write_config(T, {"ideas": {"inbox": "~acct-nobody/inbox", "host": "beta"}})
    rc, out, err = run("check")
    check("T8 check leaves another host's inbox alone", (rc, "runs on beta" in out), (0, True))
    write_config(T, {"ideas": {"inbox": str(inbox), "host": "Alpha"}})  # read as the core spells a host: alpha
    rc, out, _ = run("ideas", "--dry-run")
    check("T8 dry run files nothing, and takes no lock", (rc, sorted(os.listdir(inbox)), state.exists(),
                                                         (state.parent / "ideas.lock").exists()), (0, [], False, False))
    contains("T8 dry run names the note", out, "would file telegram-bot-12.md")
    cut = inbox / "telegram-bot-12.md"
    cut.write_text("a kettle that texts when it boils\n", encoding="utf-8")  # a run cut before its record
    rc, out, _ = run("ideas", "--dry-run")
    contains("T8 dry run names a note already there as a record", out, "would record telegram-bot-12.md")
    contains("T8 dry run leaves it out of what it would file", out, "filed before")
    cut.unlink()
    check("T8 dry run reacts to nothing, confirms nothing", (STUB.of("setMessageReaction"), STUB.dropped), ([], []))
    rc, out, err = run("ideas", CLAUDE_UNATTENDED="1")
    check("T8 ideas runs unattended, on its host spelt in capitals", rc, 0)
    check("T8 one note, by the message's id", sorted(os.listdir(inbox)), ["telegram-bot-12.md"])
    note = inbox / "telegram-bot-12.md"
    check("T8 the note is the text", note.read_text(encoding="utf-8"), "a kettle that texts when it boils\n")
    check("T8 the note's time is the message's", int(note.stat().st_mtime),
          next(u["message"]["date"] for u in json.loads(FIXTURE.read_text(encoding="utf-8"))["result"]
               if u.get("message", {}).get("message_id") == 12) + STUB.shift)
    check("T8 a receipt on the filed message only", [(q["chat_id"], q["message_id"]) for q in STUB.of("setMessageReaction")],
          [(OWNER, 12)])
    for word in ("1 not the owner", "1 not private", "1 forward", "1 not text", "1 blank", "1 command", "1 edit"):
        contains("T8 counted: %s" % word, out, word)
    for word in ("hello bot", "kettle", "someone else", "Stranger"):
        contains("T8 no message text or name printed: %s" % word, out + err, word, present=False)
    check("T8 nothing answered to the stranger", STUB.of("sendMessage"), [])
    st = json.loads(state.read_text(encoding="utf-8"))
    check("T8 the state records the filed message", [(r["bot"], r["chat"], r["message"]) for r in st["filed"]],
          [(BOT_ID, OWNER, 12)])
    check("T8 the state holds no text and no offset", ("kettle" in state.read_text(encoding="utf-8"), "offset" in st),
          (False, False))
    polls = STUB.of("getUpdates")
    check("T8 read with no offset, then confirmed past the last", ("offset" in polls[-2], polls[-1].get("offset")),
          (False, 5009))
    check("T8 every update read is confirmed", (STUB.dropped, STUB.updates), (list(range(5001, 5009)), []))
    contains("T8 says so", out, "8 updates confirmed")

    # T9 — nothing files twice: Telegram replays what a cut run never confirmed, and Sparks has moved the note
    shutil.move(str(note), str(T / "sparks-took-it.md"))
    STUB.reset()
    STUB.load_fixture()
    rc, out, _ = run("ideas")
    check("T9 the replay files nothing", (rc, "0 ideas filed" in out, "1 filed before" in out, os.listdir(inbox)),
          (0, True, True, []))
    check("T9 its receipt set again", STUB.of("setMessageReaction")[-1]["message_id"], 12)
    # a quiet week: Telegram numbers the next update at random, lower than any before; nothing hides it
    STUB.reset()
    STUB.updates = [update(123, 41, "after a quiet week")]
    rc, out, _ = run("ideas")
    check("T9 a lower update id after a quiet week is filed", (rc, (inbox / "telegram-bot-41.md").exists()), (0, True))
    # a new bot numbers its messages from 1 again: a note holding the name keeps it, the new idea gets its own
    (inbox / "telegram-bot-12.md").write_text("an old bot's note\n", encoding="utf-8")
    write_bot(T, {"token": TK, "bot_id": 7, "bot_username": "rig_bot", "owner": OWNER})
    STUB.reset()
    STUB.updates = [update(7100, 12, "a new bot's idea")]
    rc, out, _ = run("ideas")
    check("T9 another message's note keeps its name",
          (rc, (inbox / "telegram-bot-12.md").read_text(encoding="utf-8"),
           (inbox / "telegram-bot-12-2.md").read_text(encoding="utf-8")), (0, "an old bot's note\n", "a new bot's idea\n"))
    write_bot(T, {"token": TK, "bot_id": BOT_ID, "bot_username": "rig_bot", "owner": OWNER})
    for f in list(inbox.iterdir()):
        f.unlink()
    # a run cut between a note and its record: the note with this very text is this message's own, never a -2
    STUB.reset()
    STUB.updates = [update(7150, 70, "cut short")]
    (inbox / "telegram-bot-70.md").write_text("cut short\n", encoding="utf-8")
    rc, out, _ = run("ideas")
    check("T9 an unrecorded note of this text is kept as the message's own",
          (rc, sorted(os.listdir(inbox)), "1 filed before" in out), (0, ["telegram-bot-70.md"], True))
    check("T9 …and recorded", (70 in [r["message"] for r in json.loads(state.read_text(encoding="utf-8"))["filed"]]), True)
    (inbox / "telegram-bot-70.md").unlink()
    STUB.reset()  # the same with a carriage return, which a text read would fold away
    STUB.updates = [update(7151, 74, "cut\r\nshort")]
    (inbox / "telegram-bot-74.md").write_bytes(b"cut\r\nshort\n")
    rc, out, _ = run("ideas")
    check("T9 an unrecorded note holding a carriage return is the message's own",
          (rc, sorted(os.listdir(inbox)), "1 filed before" in out), (0, ["telegram-bot-74.md"], True))
    (inbox / "telegram-bot-74.md").unlink()
    # a text that starts with a slash is an idea unless it has a command's shape
    STUB.reset()
    STUB.updates = [update(7155, 75, "/etc/hosts trick"), update(7156, 76, "/r/homelab ups hack"),
                    update(7157, 77, "/help"), update(7158, 78, "/note@rig_bot later")]
    rc, out, _ = run("ideas")
    check("T9 a path is an idea, a command is not",
          (rc, sorted(os.listdir(inbox)), "2 command" in out), (0, ["telegram-bot-75.md", "telegram-bot-76.md"], True))
    for f in list(inbox.iterdir()):
        f.unlink()
    # a pairing under way: its fresh /start <nonce> and what follows stay unconfirmed for `bot pair` to read
    STUB.reset()
    STUB.updates = [update(7160, 71, "before the start"), update(7161, 72, "/start 0123456789abcdef", sender=STRANGER),
                    update(7162, 73, "after the start")]
    rc, out, _ = run("ideas")
    check("T9 ideas around a pairing's start: both filed, the start and after left",
          (rc, sorted(os.listdir(inbox)), STUB.dropped, [u["update_id"] for u in STUB.updates]),
          (0, ["telegram-bot-71.md", "telegram-bot-73.md"], [7160], [7161, 7162]))
    contains("T9 …said", out, "2 left for a pairing's start")
    rc, out, _ = run("ideas")
    check("T9 the next run files nothing twice", (rc, "0 ideas filed" in out, len(os.listdir(inbox))), (0, True, 2))
    STUB.updates[0]["message"]["date"] -= 3600  # the start past its window: confirmed like any other
    rc, out, _ = run("ideas")
    check("T9 a stale start is confirmed", (rc, STUB.updates), (0, []))
    for f in list(inbox.iterdir()):
        f.unlink()
    # a state folder it cannot write refuses before any note; a held lock and an inbox it cannot write refuse too
    STUB.reset()
    STUB.updates = [update(7200, 50, "held back")]
    if os.geteuid() != 0:  # root writes through any mode
        os.chmod(state.parent, 0o500)
        rc, _, err = run("ideas")
        os.chmod(state.parent, 0o700)
        check("T9 an unwritable state refuses before any note",
              (rc, "does not write" in err, os.listdir(inbox), STUB.of("getUpdates"), "Traceback" in err), (2, True, [], [], False))
        os.chmod(inbox, 0o500)
        rc, _, err = run("ideas")
        os.chmod(inbox, 0o700)
        check("T9 an unwritable inbox refuses, nothing confirmed",
              (rc, "did not write" in err, STUB.dropped, "Traceback" in err), (2, True, [], False))
        own = inbox / "telegram-bot-50.md"
        own.write_text("held back\n", encoding="utf-8")  # a cut run's own note, unreadable this time
        os.chmod(own, 0)
        rc, _, err = run("ideas")
        os.chmod(own, 0o600)
        check("T9 a note that does not read refuses, never a second note beside it",
              (rc, "does not read" in err, sorted(os.listdir(inbox)), STUB.dropped), (2, True, ["telegram-bot-50.md"], []))
        own.unlink()
    kept = state.read_bytes() if state.exists() else None
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text('{"filed": [], "last_run": NaN}\n')
    rc, out, err = run("check")
    check("T9 a last_run that is no time reads as a broken state, no traceback",
          (rc, "does not read" in out + err, "Traceback" in err), (rc if rc in (1, 2) else -1, True, False))
    if kept is None:
        state.unlink()
    else:
        state.write_bytes(kept)
    import fcntl
    fd = os.open(str(state.parent / "ideas.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    rc, _, err = run("ideas")
    os.close(fd)
    check("T9 one run at a time", (rc, "another `ideas` run" in err, os.listdir(inbox)), (2, True, []))
    rc, out, _ = run("ideas")
    check("T9 then it files", (rc, os.listdir(inbox)), (0, ["telegram-bot-50.md"]))

    # T10 — a webhook set on the bot means getUpdates cannot poll it, and both check and ideas say so
    STUB.webhook = "https://example.invalid/hook"
    rc, _, err = run("ideas")
    check("T10 ideas refuses under a webhook", (rc, "409" in err, "webhook" in err), (2, True, True))
    rc, out, _ = run("check")
    check("T10 check fails the webhook, its URL unprinted", (rc, "FAIL  the webhook" in out, "example.invalid" in out),
          (1, True, False))
    STUB.webhook = ""

    # T11 — the receipt is a courtesy: a reaction Telegram refuses leaves the note filed
    STUB.reset()
    STUB.updates = [update(7300, 60, "a second idea")]
    STUB.react_mode = "fail"
    rc, out, err = run("ideas")
    check("T11 filed though the receipt failed", (rc, (inbox / "telegram-bot-60.md").exists()), (0, True))
    contains("T11 the miss is said", err, "the receipt on message 60 did not set")

    # T12 — the state: one that does not read refuses; never a fresh start
    state.write_text("{\"filed\": \"soon\"}", encoding="utf-8")
    rc, _, err = run("ideas")
    check("T12 an unreadable state refuses", (rc, "does not read" in err), (2, True))
    state.unlink()

    # T13 — check when ready, and when the intake has gone quiet past 12 hours
    STUB.reset()
    state.write_text(json.dumps({"filed": [], "last_run": time.time() - 600}), encoding="utf-8")
    rc, out, _ = run("check")
    check("T13 check ready exits 0", rc, 0)
    contains("T13 the pairing", out, "ok    the pairing: an owner is paired")
    contains("T13 the inbox", out, "ok    the ideas inbox")
    contains("T13 the last run", out, "ok    the intake's last run")
    state.write_text(json.dumps({"filed": [], "last_run": time.time() - 13 * 3600}), encoding="utf-8")
    rc, out, _ = run("check")
    check("T13 a last run 13 h ago fails", (rc, "over 12 h" in out), (1, True))
    rc, out, _ = run("check", TELEGRAM_RIG_HOST="gamma")
    check("T13 on another host the intake is not judged", (rc, "runs on alpha, not on this host" in out), (0, True))
    os.chmod(bot_json, 0o400)
    rc, out, _ = run("check", TELEGRAM_RIG_HOST="gamma")
    check("T13 the token's mode as it is", (rc, "present (mode 400)" in out), (0, True))
    os.chmod(bot_json, 0o600)

    # T14 — Telegram's own words reach the output scrubbed of the token
    STUB.me_mode = "say-token"
    rc, out, _ = run("check")
    check("T14 a refusal quoting the token prints <token>", (rc, "bot<token>" in out, TK in out), (1, True, False))
    STUB.me_mode = "ok"

    # T15 — the base URL: plain http only on loopback, so the token never crosses a network in clear
    rc, _, err = run("send", "--self", "hi", TELEGRAM_RIG_BOT_API="http://example.invalid")
    check("T15 plain http off loopback refused", (rc, "https" in err), (2, True))
    rc, _, err = run("send", "--self", "hi", TELEGRAM_RIG_BOT_API="https://example.invalid")
    check("T15 an https host other than Telegram's refused", (rc, "api.telegram.org" in err), (2, True))
    real = json.loads(bot_json.read_text())
    write_bot(T, dict(real, token="5:" + "Q" * 35))  # a real token's length: a loopback listener never gets it
    STUB.reset()
    rc, _, err = run("check")
    check("T15 a real-length token refused at a test base", (rc, "test seam" in err, STUB.calls), (2, True, []))
    write_bot(T, real)
    STUB.reset()
    rc, _, err = run("send", "--self", "a\udcff")
    check("T15 a text that does not encode refused, no traceback",
          (rc, "not valid UTF-8" in err, "Traceback" in err, STUB.calls), (2, True, False, []))

    # T16 — the stub is strict: a parameter the reference lacks is refused, so the tool's own calls are proved
    STUB.reset()
    got = STUB.answer("sendMessage", {"chat_id": OWNER, "text": "x", "parse_mod": None})
    check("T16 the stub refuses a misspelt parameter", got[0], 400)
    check("T16 the stub refuses an unknown method", STUB.answer("getChatHistory", {})[0], 404)

    # T17 — no verb drives an app or a key (G3, R4): the tool runs no opener, script or keystroke
    src = TOOL.read_text()
    for word in ("osascript", "System Events", "xdg-open", "key code", "\"open\""):
        contains("T17 no %s in the tool" % word, src, word, present=False)

    # T18 — the credential is in no output of any run above
    check("T18 the token printed nowhere", any(TK in t for t in seen_text), False)


if __name__ == "__main__":
    sys.exit(main())
