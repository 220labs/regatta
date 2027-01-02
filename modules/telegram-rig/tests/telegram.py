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
import hashlib
import io
import json
import os
import plistlib
import pty
import re
import select
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "bin" / "telegram-rig"
INSTALL = HERE.parent / "install.sh"
SKILL = HERE.parent / "skills" / "telegram" / "SKILL.md"
README = HERE.parent / "README.md"
FIXTURE = HERE / "fixtures" / "updates.json"
TK = "5:Zq_x"        # the stub's bot credential: synthetic, and short of the publish gate's 8 characters
OTHER_TK = "6:Wv_y"  # a credential the stub does not know
OWNER = 1001
STRANGER = 2002
BOT_ID = 5
SIG = "🤖 sent by an agent"  # modules/comms/lib/commslib.py's default robot signature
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
    "getFile": {"file_id"},
}
REQUIRED = {"sendMessage": {"chat_id", "text"}, "setMessageReaction": {"chat_id", "message_id"},
            "getFile": {"file_id"}}
UPDATE_TYPES = {"message", "edited_message", "channel_post", "edited_channel_post", "business_connection",
                "business_message", "edited_business_message", "deleted_business_messages", "message_reaction",
                "message_reaction_count", "inline_query", "chosen_inline_result", "callback_query", "shipping_query",
                "pre_checkout_query", "purchased_paid_media", "poll", "poll_answer", "my_chat_member", "chat_member",
                "chat_join_request", "chat_boost", "removed_chat_boost"}


class Stub:
    def __init__(self):
        self.cut = set()  # these files' downloads promise one byte more than they send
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
        self.files = {}  # file_id: its bytes, or the HTTP status its download answers with
        self.pypi = None  # PyPI's JSON for Telethon, served on GET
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
        if method == "getFile":
            if params["file_id"] not in self.files:
                return 400, {"ok": False, "error_code": 400, "description": "Bad Request: wrong file_id"}
            return 200, {"ok": True, "result": {"file_id": params["file_id"], "file_path": "voice/%s.oga" % params["file_id"]}}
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

    def do_GET(self):  # PyPI's JSON for `setup --check`, as STUB.pypi holds it, and a file getFile named
        got = re.fullmatch(r"/file/bot([^/]+)/voice/(\w+)\.oga", self.path)
        if got and got.group(1) == TK:
            with STUB.lock:
                STUB.calls.append(("GET file", {"file_id": got.group(2)}))
                data = STUB.files.get(got.group(2), 404)
            if isinstance(data, int):
                return self.reply(data, {"ok": False, "error_code": data, "description": "stub"})
            self.send_response(200)
            self.send_header("Content-Length", str(len(data) + (got.group(2) in STUB.cut)))
            self.end_headers()
            self.close_connection = True
            return self.wfile.write(data)
        if self.path != "/pypi/Telethon/json" or STUB.pypi is None:
            return self.reply(404, {"message": "Not Found"})
        return self.reply(200, STUB.pypi)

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
                "TELEGRAM_RIG_BOT_API": base, "TELEGRAM_RIG_PYPI": base, "TELEGRAM_RIG_HOST": "alpha", "TELEGRAM_RIG_POLL": "0.1",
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
    T = Path(tempfile.mkdtemp(prefix="telegram-rig-")).resolve()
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

    def run(*args, cwd=None, **extra):
        e = dict(env)
        e.update(extra)
        r = subprocess.run([sys.executable, str(TOOL)] + list(args), capture_output=True, text=True, env=e,
                           stdin=subprocess.DEVNULL, timeout=60, cwd=cwd)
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
        for i, answer in enumerate([text] if isinstance(text, str) else list(text)):
            deadline = time.time() + 15
            while screen.count(b"not shown") <= i and p.poll() is None and time.time() < deadline:
                drain(0.1)
            if screen.count(b"not shown") <= i:
                break  # only past a prompt: a refusal before it never gets the text to echo
            try:
                os.write(master, answer.encode() + b"\n")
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
    STUB.calls = []
    rc, _, err = run("send", "--to", "Ada", "hi")
    check("T7 --to is the user road: refused with no api_id, the bot untouched",
          (rc, "no api_id on this host" in err, STUB.calls), (2, True, []))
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

    # T19 — check --as-job: checks host, absolute inbox, and writes+removes a dot-file in inbox
    STUB.reset()
    write_bot(T, {"token": TK, "bot_id": BOT_ID, "bot_username": "rig_bot", "owner": OWNER})
    (cfg / "config.json").unlink(missing_ok=True)
    rc, out, _ = run("check", "--as-job")
    check("T19 --as-job fails with no ideas config", (rc, "no ideas in the config" in out), (1, True))
    write_config(T, {"ideas": {"inbox": str(inbox), "host": "beta"}})
    rc, out, _ = run("check", "--as-job")
    check("T19 --as-job fails on another host", (rc, "runs on beta" in out), (1, True))
    write_config(T, {"ideas": {"inbox": "rel-inbox", "host": "alpha"}})
    rc, out, _ = run("check", "--as-job")
    check("T19 --as-job fails on a relative inbox", (rc, "must be an absolute path" in out), (1, True))
    write_config(T, {"ideas": {"inbox": str(inbox), "host": "alpha"}})
    if os.geteuid() != 0:
        os.chmod(inbox, 0o500)
        rc, out, _ = run("check", "--as-job")
        os.chmod(inbox, 0o700)
        check("T19 --as-job fails on an unwritable inbox", (rc, "FAIL  the ideas inbox writable" in out), (1, True))
    state.write_text(json.dumps({"filed": [], "last_run": time.time() - 13 * 3600}), encoding="utf-8")
    rc, out, _ = run("check", "--as-job")
    check("T19 --as-job probes writable inbox, keeps no dot-file, allows stale last_run as owed",
          (rc, "ok    the ideas inbox writable" in out, "owed  the intake's last run" in out,
           [n for n in os.listdir(inbox) if n.startswith(".telegram-rig-check")]),
          (0, True, True, []))
    check("T19 --as-job judges the bot road alone, as the scheduled job runs it", "the user road" in out, False)
    state.unlink(missing_ok=True)

    # T20 — ideas --report: lag from message time to filing from state log of times and counts, never text
    log_path = state.parent / "ideas-log.jsonl"
    log_path.unlink(missing_ok=True)
    rc, out, _ = run("ideas", "--report")
    check("T20 empty report exits 0 with zero counts",
          (rc, "0 runs, 0 ideas filed" in out, "no ideas filed" in out), (0, True, True))
    rc, _, err = run("ideas", "--report", "--days", "0")
    check("T20 --days 0 refused", (rc, "--days takes 1 to 30" in err), (2, True))
    rc, _, err = run("ideas", "--report", "--days", "31")
    check("T20 --days past the log's 30 days refused", (rc, "the intake's log keeps 30 days" in err), (2, True))
    STUB.reset()
    now_t = int(time.time())
    STUB.updates = [
        {"update_id": 9101, "message": {"message_id": 81, "date": now_t - 600, "text": "secret idea text",
                                        "from": {"id": OWNER, "is_bot": False},
                                        "chat": {"id": OWNER, "type": "private"}}},
        {"update_id": 9102, "message": {"message_id": 82, "date": now_t - 300, "text": "hello",
                                        "from": {"id": STRANGER, "is_bot": False},
                                        "chat": {"id": STRANGER, "type": "private"}}},
    ]
    before_log = log_path.exists()
    rc, _, _ = run("ideas", "--dry-run")
    check("T20 dry run writes no state log", (rc, before_log, log_path.exists()), (0, False, False))
    rc, _, _ = run("ideas")
    check("T20 real run writes state log", (rc, log_path.exists()), (0, True))
    log_raw = log_path.read_text(encoding="utf-8")
    check("T20 state log holds times and counts, never text",
          ("secret idea text" in log_raw, "hello" in log_raw, TK in log_raw), (False, False, False))
    row = json.loads(log_raw.splitlines()[-1])
    check("T20 log row counts filed and skipped",
          (row["filed"], row["skipped"], len(row["items"])), (1, {"not the owner": 1}, 1))
    rc, out, _ = run("ideas", "--report")
    check("T20 report summarizes run and lag",
          (rc, "1 run, 1 idea filed; skipped: 1 not the owner" in out, "p90 " in out), (0, True, True))
    # Synthetic 10-item distribution (1..10 min) + one old row 10 days ago
    synth = [
        {"at": now_t - 10 * 86400, "filed": 1, "again": 0, "skipped": {},
         "items": [{"msg_at": now_t - 10 * 86400 - 1800, "filed_at": now_t - 10 * 86400}]},
        {"at": now_t - 60, "filed": 10, "again": 2, "skipped": {"edit": 3},
         "items": [{"msg_at": now_t - 60 * i, "filed_at": now_t} for i in range(1, 11)]},
    ]
    log_path.write_text("".join(json.dumps(r) + "\n" for r in synth), encoding="utf-8")
    rc, out, _ = run("ideas", "--report")
    check("T20 7-day report computes p50/p90/max in minutes and skips 10-day row",
          (rc, "1 run, 10 ideas filed; 2 filed before; skipped: 3 edit" in out,
           "p50 5.0 min, p90 9.0 min, max 10.0 min" in out), (0, True, True))
    rc, out, _ = run("ideas", "--report", "--days", "14")
    check("T20 14-day report includes older row", (rc, "2 runs, 11 ideas filed" in out), (0, True))
    log_path.write_text("{broken\n", encoding="utf-8")
    rc, _, err = run("ideas", "--report")
    check("T20 broken log refuses cleanly", (rc, "does not read" in err, "Traceback" in err), (2, True, False))
    STUB.reset()
    STUB.updates = [{"update_id": 9103, "message": {"message_id": 83, "date": now_t - 60, "text": "unpolled",
                                                    "from": {"id": OWNER, "is_bot": False},
                                                    "chat": {"id": OWNER, "type": "private"}}}]
    rc, _, err = run("ideas")
    bad_log = log_path.parent / "ideas-log.jsonl.bad"
    check("T20 a broken log never stops the intake: set aside, the note filed, a new log begun",
          (rc, "set aside as ideas-log.jsonl.bad" in err, (inbox / "telegram-bot-83.md").exists(),
           bad_log.read_text(encoding="utf-8"), len(log_path.read_text(encoding="utf-8").splitlines())),
          (0, True, True, "{broken\n", 1))
    bad_log.unlink(missing_ok=True)
    log_path.write_text(json.dumps({"at": now_t, "filed": 0, "again": 0, "skipped": ["bad"], "items": []}) + "\n",
                        encoding="utf-8")
    rc, _, err = run("ideas", "--report")
    check("T20 non-dict skipped refuses cleanly",
          (rc, "does not read" in err, "Traceback" in err), (2, True, False))
    log_path.unlink(missing_ok=True)
    for f in list(inbox.iterdir()):
        f.unlink()

    # T21 — install.sh on a scratch home (macOS launchd and Linux systemd user timer)
    sched_root = T / "sched"
    sched_home = sched_root / "user"
    sched_home.mkdir(parents=True)
    launch_dir = sched_home / "LaunchAgents"
    sd_dir = sched_home / ".config" / "systemd" / "user"
    stubs = sched_root / "stubs"
    stubs.mkdir()
    lc_state = sched_root / "lc-state"
    lc_calls = sched_root / "lc-calls.log"
    lc_stub = stubs / "launchctl"
    lc_stub.write_text(
        "#!/usr/bin/env python3\n"
        "import plistlib, sys\n"
        "from pathlib import Path\n"
        "state = Path(%r)\n"
        "calls = Path(%r)\n"
        "args = sys.argv[1:]\n"
        "with calls.open('a') as f: f.write(' '.join(args) + '\\n')\n"
        "verb = args[0] if args else ''\n"
        "if verb == 'print':\n"
        "    unit = state / args[1].replace('/', '_')\n"
        "    if not unit.exists(): sys.exit(113)\n"
        "    print('state = waiting')\n"
        "    last = state / 'last-exit'\n"
        "    if last.exists(): print('\\tlast exit code = ' + last.read_text().strip())\n"
        "    sys.exit(0)\n"
        "if verb == 'bootstrap':\n"
        "    p = plistlib.loads(Path(args[2]).read_bytes())\n"
        "    unit = state / (args[1].replace('/', '_') + '_' + p['Label'])\n"
        "    unit.parent.mkdir(parents=True, exist_ok=True)\n"
        "    unit.write_text(args[2])\n"
        "    sys.exit(0)\n"
        "if verb == 'bootout':\n"
        "    fail = state / 'bootout-rc'\n"
        "    if fail.exists(): sys.exit(int(fail.read_text()))\n"
        "    unit = state / args[1].replace('/', '_')\n"
        "    unit.unlink(missing_ok=True)\n"
        "    sys.exit(0)\n"
        "sys.exit(2)\n" % (str(lc_state), str(lc_calls)),
        encoding="utf-8",
    )
    lc_stub.chmod(0o755)

    sd_state = sched_root / "sd-state"
    sd_calls = sched_root / "sd-calls.log"
    sd_stub = stubs / "systemctl"
    sd_stub.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "from pathlib import Path\n"
        "state = Path(%r)\n"
        "calls = Path(%r)\n"
        "args = sys.argv[1:]\n"
        "if args and args[0] == '--user': args = args[1:]\n"
        "with calls.open('a') as f: f.write(' '.join(args) + '\\n')\n"
        "verb = args[0] if args else ''\n"
        "if verb == 'daemon-reload': sys.exit(0)\n"
        "if verb == 'enable':\n"
        "    u = args[-1]\n"
        "    state.mkdir(parents=True, exist_ok=True)\n"
        "    (state / (u + '.enabled')).write_text('1')\n"
        "    if '--now' in args: (state / (u + '.active')).write_text('1')\n"
        "    sys.exit(0)\n"
        "if verb == 'disable':\n"
        "    if (state / 'disable-fails').exists(): sys.exit(1)\n"
        "    u = args[-1]\n"
        "    (state / (u + '.enabled')).unlink(missing_ok=True)\n"
        "    if '--now' in args: (state / (u + '.active')).unlink(missing_ok=True)\n"
        "    sys.exit(0)\n"
        "if verb == 'stop':\n"
        "    (state / (args[-1] + '.active')).unlink(missing_ok=True)\n"
        "    sys.exit(0)\n"
        "if verb == 'is-enabled':\n"
        "    sys.exit(0 if (state / (args[-1] + '.enabled')).exists() else 1)\n"
        "if verb == 'is-active':\n"
        "    sys.exit(0 if (state / (args[-1] + '.active')).exists() else 3)\n"
        "if verb == 'show':\n"
        "    prop = state / ('show-' + args[args.index('-p') + 1])\n"
        "    if prop.exists(): print(prop.read_text().strip())\n"
        "    sys.exit(0)\n"
        "sys.exit(2)\n" % (str(sd_state), str(sd_calls)),
        encoding="utf-8",
    )
    sd_stub.chmod(0o755)

    # loginctl: Linger reads the `linger` file; enable-linger succeeds only where `allow` exists
    lg_state = sched_root / "lg-state"
    lg_state.mkdir()
    lg_stub = stubs / "loginctl"
    lg_stub.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "from pathlib import Path\n"
        "state = Path(%r)\n"
        "args = sys.argv[1:]\n"
        "verb = args[0] if args else ''\n"
        "if verb == 'show-user' and args[2:] == ['-p', 'Linger', '--value']:\n"
        "    print('yes' if (state / 'linger').exists() else 'no')\n"
        "    sys.exit(0)\n"
        "if verb == 'enable-linger' and len(args) == 2:\n"
        "    if not (state / 'allow').exists():\n"
        "        print('Could not enable linger: Access denied', file=sys.stderr)\n"
        "        sys.exit(1)\n"
        "    (state / 'linger').write_text('1')\n"
        "    sys.exit(0)\n"
        "sys.exit(2)\n" % str(lg_state),
        encoding="utf-8",
    )
    lg_stub.chmod(0o755)

    def run_inst(*args, script=None, drop=(), **extra):
        e = dict(env)
        e.update({
            "HOME": str(sched_home),
            "TELEGRAM_RIG_MAIN_TOOL": str(TOOL),
            "TELEGRAM_RIG_LAUNCH_DIR": str(launch_dir),
            "TELEGRAM_RIG_LAUNCHCTL": str(lc_stub),
            "TELEGRAM_RIG_SYSTEMD_DIR": str(sd_dir),
            "TELEGRAM_RIG_SYSTEMCTL": str(sd_stub),
            "TELEGRAM_RIG_LOGINCTL": str(lg_stub),
            "TELEGRAM_RIG_RETRY": "0.01",
            "TELEGRAM_RIG_PYTHON": sys.executable,
        })
        e.update(extra)
        for k in drop:
            e.pop(k, None)
        r = subprocess.run(["sh", str(script or INSTALL)] + list(args), capture_output=True, text=True, env=e,
                           stdin=subprocess.DEVNULL, timeout=60)
        seen_text.extend([r.stdout, r.stderr])
        return r.returncode, r.stdout, r.stderr

    rc, out, _ = run_inst()
    check("T21 install.sh with no args prints usage hint", (rc, "--schedule" in out), (0, True))
    rc, _, _ = run_inst("--unknown")
    check("T21 install.sh rejects unknown flag", rc, 2)

    # A $0 reached through a linked skills folder, as /telegram's SKILL.md runs it, still names the module
    login_skills = sched_root / "login" / "skills"
    login_skills.mkdir(parents=True)
    (login_skills / "telegram").symlink_to(INSTALL.parent / "skills" / "telegram")
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin",
                          script="%s/telegram/../../install.sh" % login_skills)
    check("T21 install.sh through a linked skill folder names the module's own folder",
          "(sh %s --schedule)" % INSTALL.resolve() in out, True)

    # The job's REGATTA_CONFIG and REGATTA_STATE are written whether or not the caller exports them
    dflt = {"REGATTA_CONFIG": str((sched_home / ".config" / "regatta").resolve()),
            "REGATTA_STATE": str((sched_home / ".local" / "state" / "regatta").resolve())}
    _, unset_out, _ = run_inst("--schedule", "--dry-run", TELEGRAM_RIG_OS="Linux",
                               drop=("REGATTA_CONFIG", "REGATTA_STATE"))
    _, set_out, _ = run_inst("--schedule", "--dry-run", TELEGRAM_RIG_OS="Linux", **dflt)
    check("T21 the job's definition is the same with the defaults exported or not",
          (unset_out == set_out, 'Environment="REGATTA_CONFIG=%s"' % dflt["REGATTA_CONFIG"] in unset_out,
           'Environment="REGATTA_STATE=%s"' % dflt["REGATTA_STATE"] in unset_out),
          (True, True, True))

    # Darwin (launchd)
    STUB.reset()
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --check off before schedule", (rc, "owed  schedule: off" in out), (1, True))
    rc, out, _ = run_inst("--schedule", "--dry-run", TELEGRAM_RIG_OS="Darwin")
    plist_file = launch_dir / "dev.regatta.telegram-rig.ideas.plist"
    check("T21 Darwin --schedule --dry-run writes nothing and calls no launchctl",
          (rc, "<integer>900</integer>" in out, "nothing written or loaded" in out,
           plist_file.exists(), lc_calls.exists()),
          (0, True, True, False, False))
    if os.geteuid() != 0:
        os.chmod(inbox, 0o500)
        rc, out, _ = run_inst("--schedule", TELEGRAM_RIG_OS="Darwin")
        os.chmod(inbox, 0o700)
        check("T21 Darwin --schedule refuses unwritable inbox before writing plist",
              (rc, "FAIL  the ideas inbox writable" in out, plist_file.exists(), lc_calls.exists()),
              (1, True, False, False))
    other_tool = sched_root / "main-bin" / "telegram-rig"
    other_tool.parent.mkdir()
    other_tool.write_bytes(TOOL.read_bytes() + b"\n# main moved\n")
    STUB.reset()
    rc, _, err = run_inst("--schedule", TELEGRAM_RIG_OS="Darwin", TELEGRAM_RIG_MAIN_TOOL=str(other_tool))
    check("T21 --schedule refuses while the main checkout's tool differs, before any probe or write",
          (rc, "differs from this one" in err, plist_file.exists(), lc_calls.exists(), STUB.calls),
          (2, True, False, False, []))
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin", TELEGRAM_RIG_MAIN_TOOL=str(other_tool))
    check("T21 --check says owed while the main checkout's tool differs",
          (rc, "owed  the main checkout's tool is this one" in out), (1, True))
    other_tool.write_bytes(TOOL.read_bytes())
    other_lib = sched_root / "lib" / "voicelib.py"
    other_lib.parent.mkdir()
    other_lib.write_text("# main's older library\n")
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin", TELEGRAM_RIG_MAIN_TOOL=str(other_tool))
    check("T21 --check says owed while the main checkout's voice library differs",
          (rc, "owed  the main checkout's tool is this one" in out), (1, True))
    other_lib.write_bytes((TOOL.parent.parent / "lib" / "voicelib.py").read_bytes())
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin", TELEGRAM_RIG_MAIN_TOOL=str(other_tool))
    check("T21 --check reads a byte-equal main tool as this one",
          "ok    the main checkout's tool is this one" in out, True)
    STUB.overlaps = 1  # check --as-job passes (getWebhookInfo clean), then ideas --dry-run fails on getUpdates
    rc, _, err = run_inst("--schedule", TELEGRAM_RIG_OS="Darwin")
    STUB.overlaps = 0
    check("T21 Darwin --schedule refuses when ideas --dry-run fails",
          (rc, "409" in err, plist_file.exists(), lc_calls.exists()), (2, True, False, False))
    STUB.reset()
    rc, out, _ = run_inst("--schedule", TELEGRAM_RIG_OS="Darwin", REGATTA_STATE=os.path.relpath(T / "state"))
    check("T21 Darwin --schedule installs plist and loads agent",
          (rc, "made  launchd agent loaded" in out, plist_file.exists()), (0, True, True))
    pdata = plistlib.loads(plist_file.read_bytes())
    check("T21 plist has 900s interval, RunAtLoad, main tool, resolved state",
          (pdata["StartInterval"], pdata["RunAtLoad"], pdata["ProgramArguments"],
           pdata["EnvironmentVariables"]["REGATTA_STATE"], pdata["StandardOutPath"]),
          (900, True, [sys.executable, str(TOOL), "ideas"], str((T / "state").resolve()),
           str((T / "state" / "telegram-rig" / "ideas-launchd.log").resolve())))
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --check passes once scheduled", (rc, "ok    schedule: loaded" in out), (0, True))
    (lc_state / "last-exit").write_text("1")
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --check owes a failed last run", (rc, "owed  last run: exited 1" in out), (1, True))
    (lc_state / "last-exit").write_text("0")
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --check passes after a clean last run", (rc, "owed  last run" in out), (0, False))
    (lc_state / "last-exit").unlink()
    boots_before = lc_calls.read_text().count("bootstrap")
    rc, out, _ = run_inst("--schedule", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --schedule is idempotent",
          (rc, "ok    launchd agent loaded" in out, lc_calls.read_text().count("bootstrap")), (0, True, boots_before))
    rc, out, _ = run_inst("--unschedule", "--dry-run", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --unschedule --dry-run keeps plist", (rc, plist_file.exists()), (0, True))
    (lc_state / "bootout-rc").write_text("5")
    rc, _, err = run_inst("--unschedule", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --unschedule keeps the plist when bootout fails",
          (rc, "bootout" in err and "kept" in err, plist_file.exists()), (1, True, True))
    (lc_state / "bootout-rc").unlink()
    rc, out, _ = run_inst("--unschedule", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --unschedule boots out and deletes plist",
          (rc, "removed" in out, plist_file.exists()), (0, True, False))
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Darwin")
    check("T21 Darwin --check off after unschedule", (rc, "owed  schedule: off" in out), (1, True))

    # Linux (systemd user timer)
    STUB.reset()
    svc_file = sd_dir / "dev.regatta.telegram-rig.ideas.service"
    tmr_file = sd_dir / "dev.regatta.telegram-rig.ideas.timer"
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --check off before schedule", (rc, "owed  schedule: off" in out), (1, True))
    check("T21 Linux --check owes linger while it is off", "owed  linger: off" in out, True)
    rc, _, err = run_inst("--schedule", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --schedule refuses when linger is off and cannot be turned on",
          (rc, "sudo loginctl enable-linger" in err, svc_file.exists(), tmr_file.exists(), sd_calls.exists()),
          (1, True, False, False, False))
    (lg_state / "allow").write_text("1")
    rc, out, _ = run_inst("--schedule", "--dry-run", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --schedule --dry-run writes nothing and calls no systemctl",
          (rc, "OnUnitActiveSec=900" in out, "nothing written or loaded" in out,
           svc_file.exists(), tmr_file.exists(), sd_calls.exists()),
          (0, True, True, False, False, False))
    rc, out, _ = run_inst("--schedule", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --schedule writes service/timer and activates timer",
          (rc, "made  linger: on" in out, "made  systemd timer active" in out, svc_file.exists(), tmr_file.exists(),
           str(TOOL) in svc_file.read_text(), "OnUnitActiveSec=900" in tmr_file.read_text()),
          (0, True, True, True, True, True, True))
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --check passes once scheduled",
          (rc, "ok    schedule: active" in out, "ok    linger: on" in out), (0, True, True))
    (sd_state / "show-Result").write_text("exit-code")
    (sd_state / "show-ExecMainStatus").write_text("2")
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --check owes a failed last run",
          (rc, "owed  last run: exit-code, status 2" in out), (1, True))
    (sd_state / "show-Result").write_text("success")
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --check passes after a clean last run", (rc, "owed  last run" in out), (0, False))
    enables_before = sd_calls.read_text().count("enable --now")
    rc, out, _ = run_inst("--schedule", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --schedule is idempotent",
          (rc, "ok    systemd timer active" in out, sd_calls.read_text().count("enable --now")),
          (0, True, enables_before))
    rc, out, _ = run_inst("--unschedule", "--dry-run", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --unschedule --dry-run keeps unit files", (rc, tmr_file.exists()), (0, True))
    (sd_state / "disable-fails").write_text("1")
    rc, _, err = run_inst("--unschedule", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --unschedule keeps the units while the timer stays active",
          (rc, "still active" in err, svc_file.exists(), tmr_file.exists()), (1, True, True, True))
    (sd_state / "disable-fails").unlink()
    rc, out, _ = run_inst("--unschedule", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --unschedule removes service and timer",
          (rc, "removed" in out, svc_file.exists(), tmr_file.exists()), (0, True, False, False))
    rc, out, _ = run_inst("--check", TELEGRAM_RIG_OS="Linux")
    check("T21 Linux --check off after unschedule", (rc, "owed  schedule: off" in out), (1, True))

    # T22 — skill and README checks
    skill_text = SKILL.read_text(encoding="utf-8")
    skill_norm = " ".join(skill_text.lower().split())
    readme_text = README.read_text(encoding="utf-8")
    check("T22 skill has frontmatter and third-party send rules",
          (skill_text.startswith("---\n"), "name: telegram" in skill_text,
           "third" in skill_norm and "wait for a yes" in skill_norm,
           "never message a person on your own initiative" in skill_norm,
           "ideas --report" in skill_text),
          (True, True, True, True, True))
    check("T22 README documents Sparks notify and install.sh",
          ("Sparks" in readme_text and "notify" in readme_text and "send" in readme_text,
           "install.sh --schedule" in readme_text, "ideas --report" in readme_text),
          (True, True, True))

    # T17 — no verb drives an app or a key (G3, R4): the tool runs no opener, script or keystroke
    src = TOOL.read_text()
    for word in ("osascript", "System Events", "xdg-open", "key code", "\"open\""):
        contains("T17 no %s in the tool" % word, src, word, present=False)

    user_cases(T, run, typed)

    # T18 — the credential is in no output of any run above
    check("T18 the token printed nowhere", any(TK in t for t in seen_text), False)


# ---------------------------------------------------------------- the user road, on the fake adapter

API_ID = 4242
API_HASH = "ab" * 16  # built, never a literal of a hash's length
PHONE = "+0 12 345"  # typed at the fake login: printed, logged and kept nowhere
CODE = "24680"
TWO_STEP = "pw-x"
ALLOWED_CALLS = {"connect", "disconnect", "session.get_input_entity",  # plumbing: no request of the six
                 "get_me", "get_dialogs", "get_messages", "send_message",  # who am I, dialogs, history and by id, send
                 "download_media",  # one voice or round video note (tests/voice.py says which)
                 "send_code_request", "sign_in"}  # login's sign-in


def load_tool():
    """The tool as a module, for its pure helpers: nothing of the user road's library is imported by it."""
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("telegram_rig_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def fake_doc(**over):
    now = time.time()

    def msg(i, ago, text, mine=False, sender="Mate", media=None):
        return {"id": i, "at": now - ago, "mine": mine, "from": "me" if mine else sender, "text": text, "media": media}
    doc = {"me": {"name": "Owner One"}, "signed_in": True, "login": {"code": CODE, "twostep": TWO_STEP},
           "dialogs": [
               {"key": 1001, "name": "Owner One", "kind": "self", "unread": 0,
                "messages": [msg(1, 7200, "note to self", mine=True)]},
               {"key": -3003, "name": "Crew chat", "kind": "group", "unread": 4,
                "messages": [msg(10, 3600, "first"), msg(11, 1800, "second"), msg(12, 60, "", media="photo")]},
               {"key": 4004, "name": "+0 12 34", "kind": "person", "unread": 1, "messages": [msg(5, 900, "hi")]},
               {"key": 5005, "name": "Same Name", "kind": "person", "unread": 0, "messages": [msg(2, 9000, "a")]},
               {"key": 5006, "name": "Same Name", "kind": "person", "unread": 0, "messages": [msg(3, 9100, "b")]},
           ]}
    doc.update(over)
    return doc


def user_cases(T: Path, run, typed):
    cfg = T / "config" / "telegram-rig"
    st = T / "state" / "telegram-rig"
    st.mkdir(parents=True, exist_ok=True)
    api_p, sess = cfg / "api.json", st / "user.session"
    fake = T / "fake.json"

    def put_fake(**over):
        fake.write_text(json.dumps(fake_doc(**over)), encoding="utf-8")

    def calls():
        return json.loads(fake.read_text(encoding="utf-8")).get("calls", [])

    def fdoc():
        return json.loads(fake.read_text(encoding="utf-8"))

    def write_api(mode=0o600):
        if api_p.exists() or api_p.is_symlink():
            api_p.unlink()
        api_p.write_text(json.dumps({"api_id": API_ID, "api_hash": API_HASH}))
        os.chmod(api_p, mode)

    def write_session(mode=0o600):
        if sess.exists() or sess.is_symlink():
            sess.unlink()
        sess.write_text("a fake session\n")
        os.chmod(sess, mode)

    F = {"TELEGRAM_RIG_USER_FAKE": str(fake)}

    # U1 — check names the user road owed, never failed, on a host that has none of it
    rc, out, _ = run("check")
    contains("U1 the app owed", out, "owed  the user road's app: no api_id here")
    contains("U1 the venv owed", out, "owed  the user road's venv: not set up")
    contains("U1 the session owed", out, "owed  the user session: none on this host")
    contains("U1 nothing of the user road fails", out, "FAIL  the user", present=False)

    # U2 — api set: typed on a terminal, never echoed; refused off a terminal, unattended, or of the wrong shape
    rc, out, shown_ = typed(["api", "set"], [str(API_ID), API_HASH])
    check("U2 api set saves", (rc, "saved: the app's api_id" in out), (0, True))
    check("U2 neither value echoed", (str(API_ID) in shown_, API_HASH in shown_), (False, False))
    check("U2 api.json is 0600", stat.S_IMODE(os.stat(api_p).st_mode), 0o600)
    check("U2 api.json holds both", json.loads(api_p.read_text()), {"api_id": API_ID, "api_hash": API_HASH})
    api_p.unlink()
    rc, _, shown_ = typed(["api", "set"], ["12ab", API_HASH])
    check("U2 an api_id of letters refused, nothing saved", (rc, "not an api_id" in shown_, api_p.exists()), (2, True, False))
    rc, _, shown_ = typed(["api", "set"], [str(API_ID), "xyz"])
    check("U2 a short api_hash refused, nothing saved", (rc, "not an api_hash" in shown_, api_p.exists()), (2, True, False))
    rc, _, err = run("api", "set")
    check("U2 api set off a terminal refused", (rc, "terminal only" in err), (2, True))
    rc, _, shown_ = typed(["api", "set"], [str(API_ID), API_HASH], CLAUDE_UNATTENDED="1")
    check("U2 api set unattended refused, nothing asked", (rc, "refused under CLAUDE_UNATTENDED" in shown_,
                                                          "not shown" in shown_, api_p.exists()), (2, True, False, False))

    # U3 — the user verbs refuse an unattended caller before any call, under each marker (R16)
    write_api()
    write_session()
    put_fake()
    for marker in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
        for args in (["chats"], ["read", "--chat", "self"], ["send", "--to", "self", "hi"]):
            rc, _, err = run(*args, **dict(F, **{marker: "1"}))
            check("U3 %s refused under %s" % (args[0] if args[0] != "send" else "send --to", marker),
                  (rc, "refused under %s" % marker in err), (2, True))
    check("U3 no call reached the fake", calls(), [])
    rc, _, shown_ = typed(["login"], [PHONE], **dict(F, REGATTA_UNATTENDED="1"))
    check("U3 login unattended refused, nothing asked", (rc, "refused under REGATTA_UNATTENDED" in shown_,
                                                        "not shown" in shown_), (2, True, False))

    # U4 — custody: a missing app, a loose mode, a link, no session, a session a sync service would carry (R10, R15)
    api_p.unlink()
    rc, _, err = run("chats", **F)
    check("U4 no api_id refused", (rc, "no api_id on this host" in err), (2, True))
    write_api(0o644)
    rc, _, err = run("chats", **F)
    check("U4 api.json of mode 644 refused", (rc, "looser than 600" in err), (2, True))
    rc, out, _ = run("check")
    contains("U4 check fails a loose api.json", out, "FAIL  the user road's app")
    write_api()
    sess.unlink()
    rc, _, err = run("chats", **F)
    check("U4 no session refused", (rc, "no session on this host" in err, calls()), (2, True, []))
    other = T / "elsewhere.session"
    other.write_text("x")
    os.chmod(other, 0o600)
    os.symlink(other, sess)
    rc, _, err = run("chats", **F)
    check("U4 a session that is a link refused", (rc, "a link" in err, calls()), (2, True, []))
    rc, out, _ = run("check")
    contains("U4 check fails a linked session", out, "FAIL  the user session: a link")
    sess.unlink()
    write_session(0o644)
    rc, _, err = run("chats", **F)
    check("U4 a session of mode 644 refused", (rc, "looser than 600" in err), (2, True))
    write_session()
    for where, label in ((T / "Dropbox" / "st", "Dropbox"), (T / "Library" / "CloudStorage" / "GoogleDrive-x" / "st",
                                                            "Library/CloudStorage"), (T / "carried" / "st", ".stfolder")):
        (where / "telegram-rig").mkdir(parents=True, exist_ok=True)
        if label == ".stfolder":
            (T / "carried" / ".stfolder").mkdir()
        shutil.copy(sess, where / "telegram-rig" / "user.session")
        os.chmod(where / "telegram-rig" / "user.session", 0o600)
        rc, _, err = run("chats", REGATTA_STATE=str(where), **F)
        check("U4 a session under %s refused" % label, (rc, "a sync service carries" in err, label in err), (2, True, True))
        rc, out, _ = run("check", REGATTA_STATE=str(where))
        contains("U4 check fails the session under %s" % label, out, "FAIL  the user session: under a folder")
    check("U4 no call reached the fake", calls(), [])

    # U5 — the venv: absent refuses; present, the user verbs re-exec under it with -I; the bot road never does (R9)
    rc, _, err = run("chats")
    check("U5 no venv refused", (rc, "venv is not set up" in err), (2, True))
    venv = st / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /nowhere\n")
    mark = T / "reexec.txt"
    stand_in = venv / "bin" / "python"
    stand_in.write_text("#!/bin/sh\nprintf '%%s\\n' \"$@\" > '%s'\nexit 7\n" % mark)
    os.chmod(stand_in, 0o755)
    rc, _, _ = run("chats", "--limit", "3")
    got = mark.read_text().split("\n") if mark.exists() else []
    check("U5 chats became the venv's python", (rc, got[:1], got[2:5]), (7, ["-I"], ["chats", "--limit", "3"]))
    check("U5 the venv's python runs this tool", Path(got[1]).resolve() if len(got) > 1 else None, TOOL.resolve())
    mark.unlink()
    rc, _, err = run("chats", TELEGRAM_RIG_REEXEC="1")
    check("U5 a re-exec that did not take is refused, never looped", (rc, "did not take over" in err, mark.exists()),
          (2, True, False))
    run("check")
    run("send", "--self", "hi", "--dry-run")
    run("ideas", "--dry-run")
    run("setup", "--check", TELEGRAM_RIG_PYPI="http://127.0.0.1:9")
    check("U5 the bot road and setup --check never re-exec under the venv", mark.exists(), False)
    shutil.rmtree(venv)

    # U6 — the bot road and the fake never import Telethon: a stand-in package on PYTHONPATH would say so (R9)
    poison = T / "poison" / "telethon"
    poison.mkdir(parents=True)
    imported = T / "imported.txt"
    (poison / "__init__.py").write_text("open(%r, 'w').write('imported')\n" % str(imported))
    put_fake()
    for args in (["check"], ["send", "--self", "hi", "--dry-run"], ["ideas", "--dry-run"], ["chats"], ["setup", "--check"]):
        run(*args, PYTHONPATH=str(T / "poison"), TELEGRAM_RIG_PYPI="http://127.0.0.1:9", **F)
    check("U6 telethon imported by no bot verb and no fake run", imported.exists(), False)

    # U7 — chats: newest first, a local #N that stays the chat's, a phone-shaped name hidden, no key printed (R2)
    put_fake()
    numbers = st / "chats.json"
    if numbers.exists():
        numbers.unlink()
    rc, out, _ = run("chats", **F)
    lines = out.splitlines()
    check("U7 chats exits 0", rc, 0)
    check("U7 newest first", [ln.split()[0] for ln in lines], ["#1", "#2", "#3", "#4", "#5"])
    contains("U7 the phone-shaped name hidden", out, "(number hidden)")
    contains("U7 its number nowhere", out, "12 34", present=False)
    contains("U7 the self chat shows as Saved Messages", out, "Saved Messages")
    for key in ("1001", "3003", "4004", "5005"):
        contains("U7 key %s printed nowhere" % key, out, key, present=False)
    check("U7 one dialog call", calls(), ["connect", "get_dialogs", "disconnect"])
    rc, out, _ = run("chats", "--json", **F)
    rows = json.loads(out)
    check("U7 json rows carry no key", sorted(rows[0]), ["kind", "last", "n", "name", "unread"])
    first = {r["name"]: r["n"] for r in rows}
    doc = fake_doc()
    doc["dialogs"].append({"key": 6006, "name": "Newcomer", "kind": "person", "unread": 0,
                           "messages": [{"id": 1, "at": time.time(), "mine": False, "from": "N", "text": "x", "media": None}]})
    fake.write_text(json.dumps(doc))
    rc, out, _ = run("chats", "--json", **F)
    again = {r["name"]: r["n"] for r in json.loads(out)}
    check("U7 a new chat takes the next number", again.get("Newcomer"), "#6")
    check("U7 every other chat keeps its number", {k: v for k, v in again.items() if k != "Newcomer"}, first)
    rc, out, _ = run("chats", "--match", "crew", **F)
    check("U7 --match, case aside", [ln.split(None, 1)[0] for ln in out.splitlines()], [first["Crew chat"]])
    rc, out, _ = run("chats", "--limit", "2", **F)
    check("U7 --limit", len(out.splitlines()), 2)
    rc, _, err = run("chats", "--limit", "0", **F)
    check("U7 --limit 0 refused", rc, 2)

    # U8 — read: by #N, name and self; no read receipt, no call but history's (R11, R13)
    put_fake()
    crew = first["Crew chat"]
    rc, out, _ = run("read", "--chat", crew, **F)
    check("U8 read by #N exits 0", rc, 0)
    contains("U8 the chat's head", out, "== %s" % crew)
    contains("U8 a message", out, "Mate: first")
    contains("U8 a photo", out, "Mate: [photo]")
    check("U8 #N reads with history alone, no receipt", calls(), ["connect", "get_messages", "disconnect"])
    rc, out, _ = run("read", "--chat", "crew chat", "--last", "1", **F)
    check("U8 by name, case aside, the newest one", (rc, out.count("Mate:"), "[photo]" in out), (0, 1, True))
    rc, out, _ = run("read", "--chat", "self", "--json", **F)
    got = json.loads(out)
    check("U8 self is Saved Messages", (got["chat"], got["messages"][0]["text"], got["messages"][0]["from"]),
          ("Saved Messages", "note to self", "me"))
    rc, out, _ = run("read", "--chat", crew, "--since", "45m", **F)
    check("U8 --since an age", (rc, "first" in out, "second" in out, "[photo]" in out), (0, False, True, True))
    rc, _, err = run("read", "--chat", crew, "--since", "yesterday", **F)
    check("U8 --since of no shape refused", (rc, "--since takes" in err), (2, True))
    rc, _, err = run("read", "--chat", "#99", **F)
    check("U8 an unknown #N refused", (rc, "no chat #99" in err), (2, True))
    rc, _, err = run("read", "--chat", "Same Name", **F)
    check("U8 two chats of one name refused, by #N", (rc, "2 chats are named" in err), (2, True))
    rc, _, err = run("read", "--chat", "(number hidden)", **F)
    check("U8 a hidden name is named by its #N", (rc, "by its #N" in err), (2, True))
    rc, _, err = run("read", "--chat", "+0 12 34", **F)
    check("U8 a number never finds the chat", (rc, "no chat named" in err), (2, True))
    doc = fake_doc()
    doc["dialogs"] = [d for d in doc["dialogs"] if d["name"] != "Crew chat"]
    fake.write_text(json.dumps(doc))
    rc, _, err = run("read", "--chat", crew, **F)
    check("U8 a #N the session no longer knows refused", (rc, "`telegram-rig chats` lists it again" in err), (2, True))
    put_fake(signed_in=False)
    rc, _, err = run("read", "--chat", "self", **F)
    check("U8 a session not signed in refused", (rc, "not signed in" in err), (2, True))

    # U9 — a FLOOD_WAIT is reported with its seconds and never retried
    put_fake(fail={"get_dialogs": "flood"}, flood=42)
    rc, _, err = run("chats", **F)
    check("U9 chats under FLOOD_WAIT refused", (rc, "wait 42s" in err, calls().count("get_dialogs")), (2, True, 1))
    put_fake(fail={"get_dialogs": "unreached"})
    rc, _, err = run("chats", **F)
    check("U9 no answer refused", (rc, "could not be reached" in err), (2, True))

    # U10 — send --to: proved by reading it back (R3), as typed (no Markdown read), or exit 3
    put_fake()
    text = "a *star* and _under_ `tick`"
    rc, out, _ = run("send", "--to", crew, text, **F)
    sent = [m for d in fdoc()["dialogs"] if d["key"] == -3003 for m in d["messages"] if m.get("mine")]
    check("U10 send --to proved", (rc, "proved by reading it back" in out), (0, True))
    check("U10 the text sent as typed, and the robot's signature", [m["text"] for m in sent], [text + "\n\n" + SIG])
    check("U10 one send, one read-back", calls(), ["connect", "send_message", "get_messages", "disconnect"])
    # U10b — the signature: idempotent, no --unsigned flag, never on Saved Messages, off for household
    def last_text(key):
        return [m["text"] for d in fdoc()["dialogs"] if d["key"] == key for m in d["messages"] if m.get("mine")][-1]
    put_fake()
    rc, _, err = run("send", "--to", crew, "\r\x07", **F)
    check("U10b text that cleans empty refuses before signing", (rc, "nothing to send" in err, calls()), (2, True, []))
    put_fake()
    rc, _, _ = run("send", "--to", crew, "already\n\n" + SIG, **F)
    check("U10b a text already ending in the signature is not signed twice", (rc, last_text(-3003)),
          (0, "already\n\n" + SIG))
    put_fake()
    rc, _, _ = run("send", "--to", crew, "bare", "--unsigned", **F)
    check("U10b --unsigned is refused as an unknown flag, nothing sent", (rc, calls()), (2, []))
    put_fake()
    rc, out, _ = run("send", "--to", "self", "a note to me", **F)
    check("U10b --to self (Saved Messages) is never signed",
          (rc, [m["text"] for d in fdoc()["dialogs"] for m in d["messages"] if m.get("mine")][-1]), (0, "a note to me"))
    house = T / "tg-house"
    house.mkdir()
    subprocess.run(["git", "init", "-q", str(house)], check=True)
    registry = T / "tg-registry.json"
    registry.write_text(json.dumps({"repos": {}, "scopes": {"hearth": {"confidential": False,
                                                                       "repos": [str(house), "household"]}}}))
    put_fake()
    rc, _, _ = run("send", "--to", crew, "bins out", CLAUDE_REPOS_JSON=str(registry), cwd=str(house), **F)
    check("U10b a household caller sends unsigned by public registry rule", (rc, last_text(-3003)), (0, "bins out"))
    comms_cfg = T / "config" / "comms"
    comms_cfg.mkdir(parents=True, exist_ok=True)
    (comms_cfg / "signature").write_text("🤖\n@acct-robot\n", encoding="utf-8")
    (comms_cfg / "signature-unsigned").write_text("hearth\n", encoding="utf-8")
    (comms_cfg / "signoffs").write_text("🎵\nbot-loop\n·\nAI\n", encoding="utf-8")
    put_fake()
    rc, _, _ = run("send", "--to", crew, "bins out", CLAUDE_REPOS_JSON=str(registry), cwd=str(house), **F)
    check("U10b a household caller sends unsigned with overlay config in place", (rc, last_text(-3003)), (0, "bins out"))
    put_fake()
    rc, _, _ = run("send", "--to", crew, "loop line\n\n🎵 bot-loop · AI", CLAUDE_REPOS_JSON=str(registry), cwd=str(T), **F)
    check("U10b configured comms/signoffs marker is not signed over", (rc, last_text(-3003)),
          (0, "loop line\n\n🎵 bot-loop · AI"))
    put_fake()
    rc, _, _ = run("send", "--to", crew, "elsewhere", CLAUDE_REPOS_JSON=str(registry), cwd=str(T), **F)
    check("U10b outside the house, configured handle signs without @", (rc, last_text(-3003)),
          (0, "elsewhere\n\n🤖 acct-robot"))
    shutil.rmtree(comms_cfg)
    put_fake()
    rc, out, _ = run("send", "--to", "self", "x", "--dry-run", **F)
    check("U10 a dry run sends nothing", (rc, "would send to Saved Messages" in out, "send_message" in calls()),
          (0, True, False))
    for mode, want in (("lost", 3), ("other-text", 3), ("unreached", 3), ("readback-fails", 3)):
        put_fake(send=mode)
        rc, out, _ = run("send", "--to", "self", "x", **F)
        check("U10 %s is not proved" % mode, (rc, out.startswith("not proved")), (want, True))
    put_fake(fail={"send_message": "flood"}, flood=17)
    rc, _, err = run("send", "--to", "self", "x", **F)
    check("U10 a FLOOD_WAIT on send refused, once", (rc, "wait 17s" in err, calls().count("send_message")), (2, True, 1))
    put_fake(fail={"send_message": "said"})
    rc, _, err = run("send", "--to", "self", "x", **F)
    check("U10 a refusal is not sent", (rc, "not sent" in err), (2, True))
    put_fake(fail={"send_message": "server"})
    rc, out, _ = run("send", "--to", "self", "x", **F)
    check("U10 a server error is not proved", (rc, "may have gone" in out), (3, True))
    put_fake()
    rc, _, err = run("send", "--to", "self", "x" * 4097, **F)
    check("U10 over the cap refused before any call", (rc, "over Telegram's 4096" in err, calls()), (2, True, []))
    rc, _, err = run("send", "--to", "", "x", **F)
    check("U10 an empty chat name refused", (rc, "name a chat" in err), (2, True))

    # U11 — login: a terminal only; number, code and two-step without echo; the session 0600; never twice (R14)
    sess.unlink()
    put_fake(signed_in=False)
    rc, out, shown_ = typed(["login"], [PHONE, CODE, TWO_STEP], **F)
    check("U11 login signs in", (rc, "signed in as Owner One" in out), (0, True))
    check("U11 nothing typed shows", (PHONE in shown_, CODE in shown_, TWO_STEP in shown_), (False, False, False))
    check("U11 the session is 0600", stat.S_IMODE(os.stat(sess).st_mode), 0o600)
    check("U11 the sign-in calls", calls(), ["connect", "send_code_request", "sign_in", "sign_in", "get_me", "disconnect"])
    check("U11 the number kept nowhere the fake sees", PHONE in fake.read_text(), False)
    rc, _, shown_ = typed(["login"], [PHONE], **F)
    check("U11 a second login refused, nothing asked", (rc, "holds a session already" in shown_, "not shown" in shown_),
          (2, True, False))
    sess.unlink()
    put_fake(signed_in=False)
    rc, _, shown_ = typed(["login"], [PHONE, "11111"], **F)
    check("U11 a wrong code: nothing signed in, no session left", (rc, "PHONE_CODE_INVALID" in shown_, sess.exists()),
          (2, True, False))
    rc, _, shown_ = typed(["login"], ["call me"], **F)
    check("U11 a number of no shape refused", (rc, "not a phone number" in shown_, sess.exists()), (2, True, False))
    rc, _, err = run("login", **F)
    check("U11 login off a terminal refused", (rc, "terminal only" in err), (2, True))

    # U12 — the real adapter's calls, read from its source: six things and sign-in, no raw request (R13)
    import ast
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "TelethonAdapter")
    made, raw = set(), 0
    for node in ast.walk(cls):
        if isinstance(node, ast.Call):
            f, chain = node.func, []
            while isinstance(f, ast.Attribute):
                chain.insert(0, f.attr)
                f = f.value
            if isinstance(f, ast.Name) and f.id == "self" and chain[:1] == ["client"]:
                if len(chain) == 1:
                    raw += 1  # self.client(SomeRequest()): a call outside the six
                else:
                    made.add(".".join(chain[1:]))
    check("U12 the adapter calls only the allowed", sorted(made - ALLOWED_CALLS), [])
    check("U12 and each of the six things", sorted({"get_me", "get_dialogs", "get_messages", "send_message", "download_media"} - made), [])
    check("U12 no raw request", raw, 0)
    src = TOOL.read_text(encoding="utf-8")
    check("U12 no TL function imported", ("tl.functions" in src, "telethon.sync" in src), (False, False))
    contains("U12 a FLOOD_WAIT never slept through", src, "flood_sleep_threshold=0")
    contains("U12 the text sent as typed", src, "parse_mode=None")
    def imports_telethon(node):
        return any(isinstance(n, (ast.Import, ast.ImportFrom)) and any(
            x.split(".")[0] == "telethon" for x in ([a.name for a in n.names] if isinstance(n, ast.Import)
                                                    else [n.module or ""])) for n in ast.walk(node))
    homes = sorted(fn.name for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef) and imports_telethon(fn))
    top = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.ClassDef)) and imports_telethon(n)]
    check("U12 telethon imported in two functions only, never at the top", (homes, top),
          (["__init__", "telethon_module"], []))

    # U13 — setup: its pins, pyaes from its hashed sdist, --check's PyPI age, a dry run that writes nothing (R9)
    mod = load_tool()
    pins = mod.pins()
    check("U13 the three wheels pinned", sorted(pins), ["pyasn1", "rsa", "telethon"])
    reqs = (TOOL.parent.parent / "requirements.txt").read_text()
    contains("U13 the requirements name pyaes' sdist hash the tool pins", reqs, mod.PYAES[3])
    good = io.BytesIO()
    with tarfile.open(fileobj=good, mode="w:gz") as tf:
        for f in mod.PYAES_FILES:
            body = ("# %s\n" % f).encode()
            info = tarfile.TarInfo("pyaes-1.6.1/pyaes/%s" % f)
            info.size = len(body)
            tf.addfile(info, io.BytesIO(body))
    data = good.getvalue()
    site = T / "site"
    site.mkdir()
    try:
        mod.unpack_pyaes(data, site)
        hashed = "unpacked"
    except mod.Refused as e:
        hashed = str(e)
    check("U13 an sdist not the pinned one refused, nothing written", ("not the pinned one" in hashed, list(site.iterdir())),
          (True, []))
    mod.PYAES = mod.PYAES[:3] + (hashlib.sha256(data).hexdigest(),)
    mod.unpack_pyaes(data, site)
    check("U13 its four modules unpacked", sorted(p.name for p in (site / "pyaes").iterdir()), sorted(mod.PYAES_FILES))
    contains("U13 a RECORD with each file's hash", (site / "pyaes-1.6.1.dist-info" / "RECORD").read_text(),
             "pyaes/aes.py,sha256=")
    rc, out, _ = run("setup", "--dry-run")
    check("U13 setup --dry-run writes nothing", (rc, "would build" in out, (st / "venv").exists()), (0, True, False))
    (st / "venv").mkdir()
    rc, _, err = run("setup")
    check("U13 a venv folder not the rig's refused", (rc, "not a venv this rig made" in err), (2, True))
    (st / "venv").rmdir()
    day = 86400
    for age, word in ((8, "ok    "), (120, "note  ")):
        STUB.pypi = {"info": {"version": "1.46.0"}, "releases": {"1.46.0": [
            {"upload_time_iso_8601": time.strftime("%Y-%m-%dT%H:%M:%S.000000Z", time.gmtime(time.time() - age * day))}]}}
        rc, out, _ = run("setup", "--check")
        check("U13 --check, the newest %d days old" % age, (rc, word + "PyPI's newest Telethon: 1.46.0, %d days old" % age in out,
                                                          "past 90 days" in out), (1, True, age > 90))
        contains("U13 --check owes the venv", out, "owed  the venv: not set up")
    STUB.pypi = None
    rc, out, _ = run("setup", "--check")
    contains("U13 PyPI unanswered: the age unknown", out, "note  PyPI's newest Telethon: unknown")
    rc, _, err = run("setup", "--check", TELEGRAM_RIG_PYPI="https://example.invalid")
    check("U13 a PyPI that is not PyPI refused", (rc, "must be https://pypi.org" in err), (2, True))

    # U15 — one user run at a time, the login's edges, waits, the caps, history's newest, a venv that cannot run
    sess.write_text("a fake session\n", encoding="utf-8")
    os.chmod(sess, 0o600)
    put_fake()
    import fcntl
    held = os.open(str(st / "user.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(held, fcntl.LOCK_EX)
    rc, _, err = run("chats", **F)
    check("U15 a second user run refused while one holds the session", (rc, "another telegram-rig run" in err, calls()),
          (2, True, []))
    sess.unlink()  # as a login under way that holds the lock: its session made after another's presence check
    rc, _, shown_ = typed(["login"], [PHONE], **F)
    sess.write_text("the other login's session\n", encoding="utf-8")
    os.chmod(sess, 0o600)
    rc2, _, shown2 = typed(["login"], [PHONE], **F)
    check("U15 a login refused by another's lock asks nothing and removes nothing",
          (rc, "another telegram-rig run" in shown_, "not shown" in shown_, rc2, sess.exists()), (2, True, False, 2, True))
    os.close(held)
    rc, _, _ = run("chats", **F)
    check("U15 and it runs once that one ends", rc, 0)
    put_fake()
    other = T / "another-name"
    os.link(str(sess), str(other))
    rc, _, err = run("chats", **F)
    check("U15 a session with a second name refused", (rc, "a second name" in err, calls()), (2, True, []))
    other.unlink()
    put_fake(fail={"get_dialogs": "flood"}, flood=None)
    rc, _, err = run("chats", **F)
    check("U15 a wait with no seconds named reads without a number", (rc, "asks to wait before" in err, "None" in err),
          (2, True, False))
    now = time.time()
    doc = fake_doc()
    doc["dialogs"][1]["messages"] = [{"id": i, "at": now - 3000 + i, "mine": False, "from": "Mate", "text": "m%d" % i,
                                      "media": None} for i in range(1, 251)]
    fake.write_text(json.dumps(doc), encoding="utf-8")
    rc, out, err = run("read", "--chat", crew, "--since", "2h", **F)
    check("U15 --since past the cap: the newest 200, and a note", (rc, out.count("Mate:"), "Mate: m250\n" in out,
          "Mate: m51\n" in out, "Mate: m50\n" in out, "note: the newest 200" in err), (0, 200, True, True, False, True))
    rc, out, _ = run("read", "--chat", crew, "--since", "2h", "--last", "3", **F)
    check("U15 --since with --last: the newest three", (rc, out.count("Mate:"), "Mate: m250\n" in out, "m247" in out),
          (0, 3, True, False))
    rc, _, err = run("read", "--chat", crew, "--last", "1001", **F)
    check("U15 --last over its cap refused", (rc, "--last takes 1 to 1000" in err), (2, True))
    rc, _, err = run("chats", "--limit", "1001", **F)
    check("U15 --limit over its cap refused", (rc, "--limit takes 1 to 1000" in err), (2, True))
    sess.unlink()
    put_fake(signed_in=False)
    rc, _, shown_ = typed(["login"], [PHONE, ""], **F)
    check("U15 an empty code refused before sign-in, no session left",
          (rc, "no code typed" in shown_, calls().count("sign_in"), sess.exists()), (2, True, 0, False))
    put_fake(signed_in=False, login={"code": CODE, "twostep": " pw x "})
    rc, out, _ = typed(["login"], [PHONE, CODE, " pw x "], **F)
    check("U15 a two-step password keeps its spaces", (rc, "signed in as" in out), (0, True))
    sess.unlink()
    put_fake(signed_in=False, fail={"get_me": "unreached"})
    rc, _, shown_ = typed(["login"], [PHONE, CODE, TWO_STEP], **F)
    check("U15 signed in, the first read failed: the session kept", (rc, "is kept" in shown_, sess.exists()),
          (2, True, True))
    sess.unlink()
    put_fake(signed_in=False, fail_after_auth=True)
    rc, _, shown_ = typed(["login"], [PHONE, CODE, TWO_STEP], **F)
    check("U15 lost after Telegram's sign-in, inside the login: the session kept", (rc, "is kept" in shown_, sess.exists()),
          (2, True, True))
    sess.unlink()
    rc, _, err = run("setup", REGATTA_UNATTENDED="1")
    check("U15 setup's build refused unattended", (rc, "refused under REGATTA_UNATTENDED" in err, (st / "venv").exists()),
          (2, True, False))
    for bad in ("0001-01-01", "9999-12-31", "99999999999d", "999999999d"):
        rc, _, err = run("read", "--chat", "self", "--since", bad, **F)
        check("U15 --since %s refused, no traceback" % bad, (rc, "Traceback" in err), (2, False))
    venv = st / "venv"
    site = venv / "lib" / "python3.99" / "site-packages"
    site.mkdir(parents=True)
    (venv / "bin").mkdir()
    (venv / "pyvenv.cfg").write_text("home = /nowhere\n")
    for name, (version, _sha) in mod.pins().items():
        (site / ("%s-%s.dist-info" % (name, version))).mkdir()
    (site / ("%s-%s.dist-info" % (mod.PYAES[0], mod.PYAES[1]))).mkdir()
    os.symlink(str(T / "a-python-gone"), str(venv / "bin" / "python"))
    rc, out, _ = run("setup", "--check")
    check("U15 a venv whose python is gone fails --check", (rc, "FAIL  the venv" in out, "does not run" in out),
          (1, True, True))
    rc, out, _ = run("check")
    contains("U15 and fails check", out, "FAIL  the user road's venv")
    (site / "rsa-4.9.1.dist-info").rename(site / "rsa-4.9.dist-info")
    rc, out, _ = run("setup", "--check")
    contains("U15 a pin other than requirements' fails --check, named", out, "rsa 4.9, not 4.9.1")
    shutil.rmtree(venv)
    import asyncio
    import sqlite3
    from types import SimpleNamespace
    ad = object.__new__(mod.TelethonAdapter)
    ad.loop = asyncio.new_event_loop()
    ad.client = SimpleNamespace(disconnect=lambda: None)  # Telethon's, with no loop running: it ran the loop itself
    try:
        ad.close()
        closed = "quiet"
    except Exception as e:  # noqa: BLE001 — what the case reports
        closed = repr(e)
    check("U15 close takes a disconnect that returned None", (closed, ad.loop.is_closed()), ("quiet", True))

    def boom():
        raise RuntimeError("gone")
    ad.loop, ad.client = asyncio.new_event_loop(), SimpleNamespace(disconnect=boom)
    try:
        ad.close()
        closed = "quiet"
    except Exception as e:  # noqa: BLE001
        closed = repr(e)
    check("U15 close never raises", (closed, ad.loop.is_closed()), ("quiet", True))
    ad.sqlite3, ad.session = sqlite3, T / "s"
    check("U15 a locked session is busy, not broken",
          ("another process" in ad.unreadable(sqlite3.OperationalError("database is locked")),
           "Devices" in ad.unreadable(sqlite3.DatabaseError("file is not a database"))), (True, True))
    contains("U15 a server error Telethon retried reaches the rig as itself", src, "raise_last_call_error=True")

    write_api()
    write_session()
    saved_cases(T, run, fake, F)

    # U14 — nothing of the account reached any output: the api_hash, the number, the code
    check("U14 the api_hash printed nowhere", any(API_HASH in t for t in seen_text), False)
    check("U14 the number printed nowhere", any(PHONE in t for t in seen_text), False)
    check("U14 the code printed nowhere", any(CODE in t for t in seen_text), False)


def saved_cases(T, run, fake, F):
    """S8: the unattended Saved Messages job, its durable cursor, custody and oldest-first batches."""
    import fcntl
    st = T / "state" / "telegram-rig"
    inbox = T / "saved-inbox"
    inbox.mkdir()
    cursor = st / "ideas-self.json"
    cfg = {"ideas": {"inbox": str(inbox), "host": "alpha", "chats": ["self"]}}
    write_config(T, cfg)
    doc = fake_doc()
    msgs = doc["dialogs"][0]["messages"]
    msgs += [dict(msgs[0], id=2, text="", media="photo"), dict(msgs[0], id=3, text="second note")]
    fake.write_text(json.dumps(doc))
    for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
        rc, out, _ = run("ideas", "--dry-run", **dict(F, **{marker: "1"}))
        check("S8 first dry run under %s says it would start at now, writes nothing" % marker,
              (rc, "would start at now (message 3)" in out, list(inbox.iterdir()), cursor.exists()),
              (0, True, [], False))
        rc, _, err = run("ideas", "--backfill", "3", **dict(F, **{marker: "1"}))
        check("S8 --backfill refused under %s" % marker, (rc, "--backfill" in err, cursor.exists()), (2, True, False))
    rc, out, _ = run("ideas", **dict(F, CLAUDE_UNATTENDED="1"))
    check("S8 first run starts the cursor at now and files nothing", (rc, "nothing filed" in out,
          list(inbox.iterdir()), {k: json.loads(cursor.read_text())[k] for k in ("last_id", "scanned_id")}),
          (0, True, [], {"last_id": 3, "scanned_id": 3}))
    cursor.unlink()
    for bad in ("0", "201"):
        rc, _, err = run("ideas", "--backfill", bad, **F)
        check("S8 --backfill %s refused" % bad, (rc, "1 to 200" in err), (2, True))
    rc, out, _ = run("ideas", "--backfill", "3", **F)
    check("S8 attended backfill files text, leaves media", (rc, sorted(p.name for p in inbox.iterdir())),
          (0, ["telegram-self-1.md", "telegram-self-3.md"]))
    check("S8 note content and message time", ((inbox / "telegram-self-1.md").read_text(),
          int((inbox / "telegram-self-1.md").stat().st_mtime)), ("note to self\n", int(msgs[0]["at"])))
    check("S8 cursor records newest filed message", json.loads(cursor.read_text())["last_id"], 3)
    entry = json.loads((st / "ideas-log.jsonl").read_text().splitlines()[-1])
    check("S8 timing log keeps counts and times only", (entry["filed"], entry["skipped"], len(entry["items"]),
          "note to self" in json.dumps(entry)), (2, {"not text": 1}, 2, False))
    rc, out, _ = run("ideas", "--backfill", "3", **F)
    check("S8 --backfill past the first run is ignored", (rc, "first run only" in out, "0 ideas filed" in out),
          (0, True, True))
    msgs += [dict(msgs[0], id=4, text="fresh idea"), dict(msgs[0], id=5, text="their words", forward=True),
             dict(msgs[0], id=6, text="@gif cats", via_bot=True)]
    fake.write_text(json.dumps(doc))
    rc, out, _ = run("ideas", **dict(F, CLAUDE_UNATTENDED="1"))
    check("S8 unattended intake files the owner's text, leaves a forward and a bot's message",
          (rc, sorted(p.name for p in inbox.iterdir()), json.loads(cursor.read_text())["scanned_id"]),
          (0, ["telegram-self-1.md", "telegram-self-3.md", "telegram-self-4.md"], 6))
    entry = json.loads((st / "ideas-log.jsonl").read_text().splitlines()[-1])
    check("S8 forward and via-bot counted", entry["skipped"], {"forward": 1, "via a bot": 1})
    for p in inbox.iterdir():
        p.unlink()  # Sparks already moved them: the next run must trust its durable cursor
    rc, out, _ = run("ideas", **F)
    check("S8 second run files nothing twice", (rc, "0 ideas filed" in out, list(inbox.iterdir())), (0, True, []))
    rc, _, err = run("read", "--chat", "self", **dict(F, CLAUDE_UNATTENDED="1"))
    check("S8 read still refuses unattended", (rc, "refused under CLAUDE_UNATTENDED" in err), (2, True))
    rc, out, _ = run("ideas", "--report", **F)
    check("S8 report includes Saved Messages timing", (rc, "p90" in out), (0, True))
    bot = T / "config" / "telegram-rig" / "bot.json"
    bot.rename(bot.with_suffix(".held"))
    rc, out, _ = run("check", "--as-job", **F)
    check("S8 job check needs no bot and proves the inbox", (rc, "Saved Messages" in out, "bot fallback" in out,
          "dot-file written and removed" in out), (0, True, True, True))
    bot.with_suffix(".held").rename(bot)
    sess = st / "user.session"
    sess.rename(sess.with_suffix(".held"))
    rc, out, _ = run("check", "--as-job", **F)
    check("S8 job check without the session fails and names it", (rc, "FAIL  the user session" in out,
          "Saved Messages intake needs it" in out), (1, True, True))
    write_config(T, {"ideas": dict(cfg["ideas"], host="beta")})
    rc, out, _ = run("check", **F)
    check("S8 check on a host the intake does not run on owes the session, never fails on it",
          (rc, "owed  the user session" in out, "FAIL  the user session" in out), (rc, True, False))
    check("S8 check elsewhere: the session no failure", "Saved Messages intake needs it" in out, False)
    write_config(T, cfg)
    sess.with_suffix(".held").rename(sess)
    held = os.open(str(st / "user.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(held, fcntl.LOCK_EX)
    try:
        rc, _, err = run("ideas", **F)
        check("S8 job holds the shared session lock", (rc, "another telegram-rig run" in err), (2, True))
    finally:
        os.close(held)
    sess = st / "user.session"
    sess.chmod(0o644)
    rc, _, err = run("ideas", **F)
    check("S8 loose session refused before the read", (rc, "looser than 600" in err), (2, True))
    sess.chmod(0o600)
    before = cursor.read_bytes()
    bad = fake_doc(fail={"get_messages": "flood"}, flood=17)
    fake.write_text(json.dumps(bad))
    rc, _, err = run("ideas", **F)
    check("S8 a wait leaves the cursor alone", (rc, "17s" in err, cursor.read_bytes()), (2, True, before))
    doc["dialogs"][0]["messages"] = [dict(msgs[0], id=i, text="idea %d" % i) for i in range(4, 209)]
    fake.write_text(json.dumps(doc))
    rc, out, _ = run("ideas", **F)
    check("S8 oldest pending batch, with more reported", (rc, len(list(inbox.iterdir())),
          json.loads(cursor.read_text())["last_id"], "more waiting" in out), (0, 200, 206, True))
    rc, _, _ = run("ideas", **F)
    check("S8 next batch loses no older idea", (rc, len(list(inbox.iterdir())),
          json.loads(cursor.read_text())["last_id"]), (0, 202, 208))
    # Simulate a cut between publishing the note and recording it: the note is recovered, never suffixed.
    cursor.write_text(json.dumps({"last_id": 207, "scanned_id": 207}))
    rc, out, _ = run("ideas", **F)
    check("S8 cut run recovers existing note", (rc, "1 filed before" in out,
          (inbox / "telegram-self-208-2.md").exists()), (0, True, False))
    cursor.write_text("broken")
    rc, _, err = run("ideas", **F)
    check("S8 unreadable cursor refuses", (rc, "cursor" in err, "does not read" in err), (2, True, True))
    for chats in ([], None, ["Crew chat"], ["self", "Crew chat"]):
        write_config(T, {"ideas": dict(cfg["ideas"], chats=chats)})
        rc, _, err = run("ideas", **F)
        check("S8 config cannot widen the unattended read: %r" % chats, (rc, "ideas.chats" in err), (2, True))
    write_config(T, cfg)
    # Exercise the real adapter's new history mode, including service-message progress, with no Telethon import.
    from types import SimpleNamespace
    mod = load_tool()
    ad = object.__new__(mod.TelethonAdapter)
    seen = []
    class Service:
        id = 9
    ad.client = SimpleNamespace(get_messages=lambda *args, **kw: seen.append((args, kw)) or [Service()])
    ad.run = lambda x: x
    ad.types = SimpleNamespace(MessageService=Service)
    page = ad.history("self", None, None, after=8)
    check("S8 real history uses oldest-first exclusive cursor and advances over service messages",
          (seen, page), ([(('me',), {"limit": 201, "min_id": 8, "reverse": True})],
                         {"rows": [], "more": False, "next_id": 9}))
    fwd = SimpleNamespace(id=10, media=None, out=True, sender=None, date=None, message="theirs", fwd_from=object(),
                          via_bot_id=None)
    ad.client = SimpleNamespace(get_messages=lambda *args, **kw: [fwd])
    check("S8 real history marks a forward and a bot's message for the intake",
          [(r["forward"], r["via_bot"], r["text"]) for r in ad.history("self", None, None, after=9)["rows"]],
          [(True, False, "theirs")])


if __name__ == "__main__":
    sys.exit(main())
