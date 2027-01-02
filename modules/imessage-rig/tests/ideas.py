#!/usr/bin/env python3
"""imessage-rig's `ideas`: cursor rules, scope gating, sign-off and own-send skips, age guard and guid ledger.

Synthetic Messages and Contacts stores, registry and checkouts under one scratch root; no network, no app, no grant.
Every fixture address and number comes from `tests/imessage.py` (built from parts)."""
from __future__ import annotations

import csv
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import imessage as suite
import send as sends
import view

CASES = Path(__file__).resolve().parents[3] / "docs" / "imessage-rig-2026-11-25" / "allowlist-cases.csv"


class Ideas(sends.Sends):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.inbox = root / "inbox"
        self.state = root / "state" / "imessage-rig"
        self.cur = self.state / "ideas.json"
        self.guids = self.state / "ideas-guids.json"
        self._next_row = 100

    def reset(self, *on_book: str, ideas: Any = ...) -> None:
        self.fresh(*on_book)
        if self.inbox.exists():
            shutil.rmtree(self.inbox)
        self.inbox.mkdir(parents=True)
        (self.config / "comms" / "signature").unlink(missing_ok=True)
        (self.config / "comms" / "signoffs").unlink(missing_ok=True)
        (self.config / "wharf-runs" / "host").unlink(missing_ok=True)
        self.set_ideas({"inbox": str(self.inbox), "chats": ["self"], "prefix": "idea:"} if ideas is ... else ideas,
                       on_book="public" in on_book)
        self._next_row = 100

    def set_ideas(self, ideas: Any, on_book: bool = False) -> None:
        if on_book:
            doc: dict[str, Any] = {"chats": "torn"}  # proves old list is ignored when public is on the book
        else:
            raw = json.loads(self.old["public"].read_text(encoding="utf-8"))
            doc = raw if isinstance(raw, dict) else {"chats": view.OLD["public"]}
        if ideas is None:
            doc.pop("ideas", None)
        else:
            doc["ideas"] = ideas
        self.old["public"].write_text(json.dumps(doc), encoding="utf-8")

    def add_msg(
        self,
        chat_id: int,
        text: str | None,
        *,
        from_me: int = 1,
        when_ts: float | None = None,
        guid: str | None = None,
        blob: bytes | None = None,
        item_type: int = 0,
        assoc: int = 0,
        rowid: int | None = None,
        service: str = "iMessage",
        joined: bool = True,
    ) -> int:
        ts = time.time() if when_ts is None else when_ts
        date_val = None if when_ts == 0 else int((ts - suite.EPOCH) * 1e9)
        with sqlite3.connect(self.root / "chat.db") as c:
            if rowid is None:
                cur_max = int(c.execute("select coalesce(max(ROWID), 0) from message").fetchone()[0])
                rid = max(self._next_row, cur_max + 1)
                self._next_row = rid + 1
            else:
                rid = rowid
            g = ("idea-guid-%d" % rid) if guid is None else guid
            c.execute(
                "insert into message (ROWID, guid, date, is_from_me, text, attributedBody, handle_id, "
                "is_sent, is_finished, error, item_type, associated_message_type, service, account) "
                "values (?, ?, ?, ?, ?, ?, 0, 1, 1, 0, ?, ?, ?, ?)",
                (rid, g, date_val, from_me, text, blob, item_type, assoc, service, "P:" + suite.OWN_PHONE),
            )
            if joined:
                c.execute("insert into chat_message_join values (?, ?)", (chat_id, rid))
        c.close()
        return rid

    def sql(self, *statements: str) -> None:
        with sqlite3.connect(self.root / "chat.db") as c:
            for q in statements:
                c.execute(q)
        c.close()

    def empty(self) -> None:
        for p in self.inbox.iterdir():
            p.unlink()

    def notes(self) -> dict[str, str]:
        return {p.name: p.read_text(encoding="utf-8").strip() for p in sorted(self.inbox.iterdir())}


def listed_cases(w: Ideas) -> None:
    """Every `ideas` row of the design's table, on the old lists and on the book."""
    if not CASES.is_file():
        print("skip  the design's table of cases is not in this copy")
        return
    with CASES.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.reader(f) if "ideas" in r[2] and "registry" not in r[2]]
    suite.check("the table's ideas rows", len(rows), 3)
    for on_book in ((), ("public", "acme")):
        label = "on the book" if on_book else "old lists"
        w.reset(*on_book)
        if on_book:
            # Drop Climbing from the book's public list so we prove prefix follows the book, not the old list.
            w.put_book("public", [r for r in view.BOOK["public"] if r["name"] != "Climbing"])
        rc, out, _ = w.run("open", "ideas")
        suite.check("%s; first run sets cursor" % label, (rc, out.startswith("first run"), w.notes()), (0, True, {}))
        w.add_msg(1, "self idea", from_me=1, guid="g-self-1")
        w.add_msg(2, "idea: public jane idea", from_me=1, guid="g-pub-jane")
        w.add_msg(3, "idea: climbing idea", from_me=1, guid="g-pub-climb")
        w.add_msg(4, "idea: acme sam idea", from_me=1, guid="g-acme-sam")
        w.add_msg(5, "idea: acme launch idea", from_me=1, guid="g-acme-grp")
        w.add_msg(7, "idea: beta idea", from_me=1, guid="g-beta")
        w.add_msg(8, "idea: both listed idea", from_me=1, guid="g-both")
        w.add_msg(9, "idea: unlisted idea", from_me=1, guid="g-unlisted")
        for who, _chat, _verb, want, _why in rows:
            caller = "mixed" if who.startswith("mixed") else {"open": "open", "inside X": "acme"}[who]
            if want == "refused":
                rc, _, err = w.run(caller, "ideas")
                suite.check("%s; %s refused" % (label, who), (rc, "confidential or mixed" in err, w.notes()), (2, True, {}))
        rc, _, _ = w.run("both", "ideas")
        suite.check("%s; in X and Y refused" % label, (rc, w.notes()), (2, {}))
        rc, out, _ = w.run("open", "ideas")
        want_notes = {"imessage-g-self-1.md": "self idea", "imessage-g-pub-jane.md": "public jane idea"}
        if not on_book:
            want_notes["imessage-g-pub-climb.md"] = "climbing idea"
        suite.check("%s; open files self and its public chats only" % label, (rc, w.notes()), (0, want_notes))
    # Torn registry, unreadable scope list, unreadable book, missing comms with on-book memory, and no registry file.
    w.reset()
    torn = w.root / "torn-reg.json"
    torn.write_text("{")
    suite.check("unreadable registry refuses ideas", w.run("open", "ideas", CLAUDE_REPOS_JSON=str(torn))[0], 2)
    suite.check("no registry file lets open run", w.run("open", "ideas", CLAUDE_REPOS_JSON=str(w.root / "no-reg.json"))[0], 0)
    w.reset()
    w.old["acme"].write_text("{torn")
    suite.check("unreadable confidential scope list refuses ideas", w.run("open", "ideas")[0], 2)
    w.reset("public", "acme")
    w.book["public"].write_text("{torn")
    suite.check("unreadable comms book refuses ideas", w.run("open", "ideas")[0], 2)
    w.reset("public", "acme")
    w.memory.parent.mkdir(parents=True, exist_ok=True)
    w.memory.write_text(json.dumps({"v": 1, "imessage": ["public"], "telegram": []}))
    suite.check("on-book memory without comms refuses ideas", w.run("open", "ideas", RIG_SET='{"load_comms": null}')[0], 2)
    w.reset()
    suite.check("unattended caller (Sparks job) is allowed", w.run("open", "ideas", CLAUDE_UNATTENDED="1", REGATTA_UNATTENDED="1",
                                                                   CLAUDE_CODE_SESSION_ATTENDED="0")[0], 0)


def cursor_cases(w: Ideas) -> None:
    """Every whatsapp-rig cursor case, carried over one by one."""
    w.reset(ideas=None)
    suite.check("no ideas in config refused", w.run("open", "ideas")[0], 2)
    w.set_ideas({})
    suite.check("no ideas.inbox refused", w.run("open", "ideas")[0], 2)
    w.set_ideas({"inbox": str(w.root / "missing-inbox")})
    suite.check("missing ideas.inbox folder refused", w.run("open", "ideas")[0], 2)
    w.old["public"].write_text("{not json")
    rc, _, err = w.run("open", "ideas")
    suite.check("unreadable config refused", (rc, "does not read" in err), (2, True))
    w.reset()
    for bad_label, bad_cfg in (
        ("chats not a list", {"inbox": str(w.inbox), "chats": "self"}),
        ("prefix not a string", {"inbox": str(w.inbox), "prefix": 7}),
        ("host not a string", {"inbox": str(w.inbox), "host": ["other-box"]}),
        ("max_age_days zero", {"inbox": str(w.inbox), "max_age_days": 0}),
        ("max_age_days negative", {"inbox": str(w.inbox), "max_age_days": -2}),
        ("max_age_days bool", {"inbox": str(w.inbox), "max_age_days": True}),
        ("skip_signed int", {"inbox": str(w.inbox), "skip_signed": 123}),
    ):
        w.set_ideas(bad_cfg)
        suite.check("bad config (%s) refused" % bad_label, w.run("open", "ideas")[0], 2)
        suite.check("bad config (%s) fails check" % bad_label, w.run("open", "check")[0], 1)

    w.reset()
    rc, out, _ = w.run("open", "ideas", "--dry-run")
    suite.check("first run --dry-run touches no state or inbox",
                (rc, out.startswith("first run"), w.cur.exists(), w.guids.exists(), w.notes()), (0, True, False, False, {}))
    rc, out, _ = w.run("open", "ideas")
    suite.check("first run files nothing and sets cursor", (rc, out.startswith("first run"), w.cur.exists(), w.notes()),
                (0, True, True, {}))

    t_msg = time.time() - 300
    w.add_msg(1, "self outgoing", from_me=1, when_ts=t_msg, guid="g-out")
    w.add_msg(1, "self incoming", from_me=0, when_ts=t_msg + 10, guid="g-in")
    w.add_msg(sends.OWN_CHAT_2, "second self chat", from_me=0, when_ts=t_msg + 20, guid="g-self2")
    w.add_msg(2, "IDEA: prefixed in public", from_me=1, when_ts=t_msg + 30, guid="g-pref")
    w.add_msg(2, "idea: theirs in public", from_me=0, when_ts=t_msg + 40, guid="g-theirs")
    w.add_msg(2, "plain chatter", from_me=1, when_ts=t_msg + 50, guid="g-plain")
    w.add_msg(2, "idea:   ", from_me=1, when_ts=t_msg + 60, guid="g-empty")
    blob_text = "blob thought " + ("x" * 140)
    w.add_msg(1, None, from_me=1, when_ts=t_msg + 70, guid="g-blob",
              blob=suite.make_attributed_body("\u202d" + blob_text + "\u202c\ufffc"))

    before = w.cur.read_text(encoding="utf-8")
    rc, out, _ = w.run("open", "ideas", "--dry-run")
    suite.check("dry run counts five and changes nothing",
                (rc, "5 would file" in out, w.notes(), w.cur.read_text(encoding="utf-8")), (0, True, {}, before))
    rc, out, _ = w.run("open", "ideas")
    suite.check("real run files all five, prefix cut, blob decoded, theirs/chatter/empty skipped",
                (rc, "5 ideas filed" in out, w.notes()), (0, True, {
                    "imessage-g-blob.md": blob_text, "imessage-g-in.md": "self incoming",
                    "imessage-g-out.md": "self outgoing", "imessage-g-pref.md": "prefixed in public",
                    "imessage-g-self2.md": "second self chat",
                }))
    suite.check("note mtime matches message time", abs((w.inbox / "imessage-g-out.md").stat().st_mtime - t_msg) < 2, True)
    suite.check("no dot-file left in inbox or state",
                [p.name for d in (w.inbox, w.state) for p in d.iterdir() if p.name.startswith(".")], [])
    rc, out, _ = w.run("open", "ideas")
    suite.check("second run files nothing new", (rc, "0 ideas filed" in out), (0, True))

    # --backfill validation and behavior
    rc, _, err = w.run("open", "ideas", "--backfill", "-1", "--dry-run")
    suite.check("--backfill -1 refused", (rc, "--backfill takes 0 or more" in err), (2, True))
    rc, out, _ = w.run("open", "ideas", "--backfill", "5", "--dry-run")
    suite.check("--backfill with existing cursor said ignored", (rc, "is ignored" in out), (0, True))
    shutil.rmtree(w.state)
    for p in w.inbox.iterdir():
        p.unlink()
    rc, out, _ = w.run("open", "ideas", "--backfill", "1", "--dry-run")
    suite.check("--backfill 1 --dry-run touches nothing",
                (rc, "1 would file" in out, w.cur.exists(), w.notes()), (0, True, False, {}))
    rc, out, _ = w.run("open", "ideas", "--backfill", "1")
    suite.check("--backfill 1 files only the newest eligible idea",
                (rc, w.notes()), (0, {"imessage-g-blob.md": blob_text}))

    # Unresolved ideas.chats refuses and keeps cursor; phone number masked; confidential chat reads as missing.
    before = w.cur.read_text(encoding="utf-8")
    w.add_msg(1, "kept for later", from_me=1, guid="g-kept")
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self", "Nobody"]})
    rc_miss, _, err_miss = w.run("open", "ideas")
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self", "Sam Sample"]})
    rc_conf, _, err_conf = w.run("open", "ideas")
    suite.check("unresolved ideas chat refuses and keeps cursor",
                (rc_miss, "does not resolve" in err_miss, w.cur.read_text(encoding="utf-8")), (2, True, before))
    suite.check("confidential chat in ideas.chats refuses byte-for-byte as missing",
                (rc_conf, err_conf), (2, err_miss.replace("Nobody", "Sam Sample")))
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self", suite.JANE_PHONE]})
    rc_num, _, err_num = w.run("open", "ideas")
    suite.check("phone number in ideas.chats hidden in refusal",
                (rc_num, "(number hidden)" in err_num, suite.JANE_PHONE not in err_num), (2, True, True))

    # Torn cursor, wrong shape, dangling link, torn ledger, and cursor past store's newest message.
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"]})
    for bad_cur in ('{"aft', "[3]", '{"after": true}', '{"after": -1}'):
        w.cur.write_text(bad_cur, encoding="utf-8")
        rc, _, err = w.run("open", "ideas")
        suite.check("torn cursor %s refused" % bad_cur, (rc, "does not read" in err), (2, True))
    w.cur.unlink()
    w.cur.symlink_to(w.root / "no-such-cursor")
    suite.check("dangling symlink cursor refused", w.run("open", "ideas")[0], 2)
    w.cur.unlink()
    w.cur.write_text(before, encoding="utf-8")
    w.guids.write_text("{torn", encoding="utf-8")
    rc, _, err = w.run("open", "ideas")
    suite.check("torn guid ledger refused", (rc, "does not read" in err), (2, True))
    w.guids.unlink()
    w.cur.write_text(json.dumps({"after": 480000}), encoding="utf-8")
    rc, _, err = w.run("open", "ideas")
    suite.check("cursor past store's newest message refused", (rc, "past the store's newest message" in err), (2, True))
    w.cur.write_text(before, encoding="utf-8")
    rc, out, _ = w.run("open", "ideas")
    suite.check("kept idea filed once cursor and config restored", (rc, "1 idea filed" in out, "imessage-g-kept.md" in w.notes()),
                (0, True, True))

    # Safe filename handling for multipart, path-traversal, phone-shaped, and empty guids.
    for g, txt in (("p:0/ABC-123", "multipart"), ("../../escape", "traversal"), ("msg-" + suite.JANE_PHONE[2:], "digits"), ("", "empty guid")):
        w.add_msg(1, txt, from_me=1, guid=g)
    rc, out, _ = w.run("open", "ideas")
    names = sorted(w.notes())
    suite.check("odd guids file safely inside inbox with no escape or number",
                (rc, "4 ideas filed" in out, any("escape" in n or "555" in n or "/" in n for n in names),
                 (w.root / "escape").exists()), (0, True, False, False))

    # No self chat in store refuses when ideas.chats names self.
    no_self = w.root / "no-self.db"
    no_self.write_bytes(w.pristine)
    with sqlite3.connect(no_self) as c:
        c.execute("delete from chat where ROWID in (1, ?)", (sends.OWN_CHAT_2,))
    c.close()
    rc, _, err = w.run("open", "ideas", IMESSAGE_RIG_DB=str(no_self))
    suite.check("missing self chat refuses cleanly", (rc, "no chat with yourself" in err), (2, True))


def filter_cases(w: Ideas) -> None:
    """Copy dedup (within 5 s), sign-offs & own sends, tapbacks, age guard, and 5,000-guid ledger."""
    w.reset()
    w.run("open", "ideas")  # set initial cursor
    t0 = time.time() - 120

    # Two copies of one message within 5 s (same run, across self chats and directions) file once; > 5 s apart file twice.
    w.add_msg(1, "same idea once", from_me=1, when_ts=t0, guid="dup-1")
    w.add_msg(sends.OWN_CHAT_2, "same idea once", from_me=0, when_ts=t0 + 3.0, guid="dup-2")
    w.add_msg(1, "same idea once", from_me=1, when_ts=t0 + 10.0, guid="dup-3")
    rc, out, _ = w.run("open", "ideas")
    suite.check("same-run copies within 5 s file once; 10 s later files again",
                (rc, "2 ideas filed" in out, sorted(w.notes())), (0, True, ["imessage-dup-1.md", "imessage-dup-3.md"]))

    # Cross-run copy arriving within 5 s under a new guid skips too.
    w.add_msg(1, "same idea once", from_me=0, when_ts=t0 + 12.0, guid="dup-4")
    rc, out, _ = w.run("open", "ideas")
    suite.check("cross-run loopback copy within 5 s skipped", (rc, "0 ideas filed" in out), (0, True))

    # Sign-offs, rig own sends (local and from another host), comms signature & signoffs, tapbacks & group events.
    (w.config / "comms" / "signature").write_text("🤖 @bot-acct\n", encoding="utf-8")
    (w.config / "comms" / "signoffs").write_text("🎵\nbot-loop\n·\nAI\n|\n— channel\n", encoding="utf-8")
    # Real local send --self (writes SELF_SIGNOFF via stand-in osascript)
    suite.check("local send --self succeeds", w.run("open", "send", "--self", "local notice")[0], 0)
    # Direct --self made on another host (no sends.jsonl entry needed; skipped by SELF_SIGNOFF alone)
    w.add_msg(1, "remote host notice\n\n🤖 imessage-rig", from_me=1, when_ts=t0 + 30, guid="so-remote-self")
    w.add_msg(1, "remote host loopback\n\n🤖 imessage-rig  \n", from_me=0, when_ts=t0 + 31, guid="so-remote-loop")
    w.add_msg(1, "outbox notice\n\n🎵 bot-loop · AI", from_me=1, when_ts=t0 + 32, guid="so-outbox")
    w.add_msg(1, "channel notice\n\n— channel", from_me=1, when_ts=t0 + 33, guid="so-channel")
    w.add_msg(2, "idea: direct to fallback\n\n🤖 sent by an agent", from_me=1, when_ts=t0 + 34, guid="so-fallback")
    w.add_msg(2, "idea: direct to custom\n\n🤖 @bot-acct", from_me=1, when_ts=t0 + 35, guid="so-comms-sig")
    w.add_msg(2, "idea: direct to stripped\n\n🤖 bot-acct", from_me=1, when_ts=t0 + 36, guid="so-comms-noment")
    w.add_msg(1, "Liked a message", from_me=1, when_ts=t0 + 37, guid="so-tapback", assoc=2000)
    w.add_msg(1, "Renamed chat", from_me=1, when_ts=t0 + 38, guid="so-grpevent", item_type=1)
    w.add_msg(1, "real fresh idea", from_me=1, when_ts=t0 + 39, guid="so-real")
    for p in w.inbox.iterdir():
        p.unlink()
    rc, out, _ = w.run("open", "ideas")
    suite.check("signed notices, own sends (local and remote), tapbacks and group events all skipped",
                (rc, w.notes()), (0, {"imessage-so-real.md": "real fresh idea"}))

    # Without comms: SELF_SIGNOFF, FALLBACK_SIGNATURE, and config skip_signed list still skip.
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"], "prefix": "idea:", "skip_signed": ["🎵 custom · AI"]})
    w.add_msg(1, "remote self no comms\n\n🤖 imessage-rig", from_me=1, guid="nc-self")
    w.add_msg(2, "idea: fallback no comms\n\n🤖 sent by an agent", from_me=1, guid="nc-fb")
    w.add_msg(1, "config signoff\n\n🎵 custom · AI", from_me=1, guid="nc-cfg")
    w.add_msg(1, "plain no comms", from_me=1, guid="nc-ok")
    for p in w.inbox.iterdir():
        p.unlink()
    rc, _, _ = w.run("open", "ideas", RIG_SET='{"load_comms": null}')
    suite.check("without comms: SELF_SIGNOFF, FALLBACK_SIGNATURE and config list skip",
                (rc, w.notes()), (0, {"imessage-nc-ok.md": "plain no comms"}))

    # skip_signed: false files external sign-offs while still skipping the rig's own sends (SELF_SIGNOFF, signature, fallback).
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"], "prefix": "idea:", "skip_signed": False})
    w.add_msg(1, "ext notice\n\n🎵 bot-loop · AI", from_me=1, guid="sf-ext")
    w.add_msg(1, "own send\n\n🤖 imessage-rig", from_me=1, guid="sf-own")
    w.add_msg(2, "idea: own direct to\n\n🤖 @bot-acct", from_me=1, guid="sf-own-to")
    w.add_msg(2, "idea: own fallback\n\n🤖 sent by an agent", from_me=1, guid="sf-own-fb")
    for p in w.inbox.iterdir():
        p.unlink()
    rc, _, _ = w.run("open", "ideas")
    suite.check("skip_signed false files external sign-off but still skips rig own sends",
                (rc, w.notes()), (0, {"imessage-sf-ext.md": "ext notice\n\n🎵 bot-loop · AI"}))

    # Whole public chat in ideas.chats (own messages only, no prefix needed) and empty ideas.chats (prefix only).
    w.set_ideas({"inbox": str(w.inbox), "chats": ["#2"]})
    w.add_msg(2, "own whole-chat idea", from_me=1, guid="wc-own")
    w.add_msg(2, "jane incoming message", from_me=0, guid="wc-theirs")
    w.add_msg(1, "self skipped when not in chats", from_me=1, guid="wc-self")
    for p in w.inbox.iterdir():
        p.unlink()
    rc, _, _ = w.run("open", "ideas")
    suite.check("whole public chat in ideas.chats files own messages only",
                (rc, w.notes()), (0, {"imessage-wc-own.md": "own whole-chat idea"}))
    w.set_ideas({"inbox": str(w.inbox), "chats": [], "prefix": "idea:"})
    w.add_msg(1, "unprefixed self", from_me=1, guid="po-plain")
    w.add_msg(1, "idea: prefixed self loopback", from_me=0, guid="po-self")
    for p in w.inbox.iterdir():
        p.unlink()
    rc, _, _ = w.run("open", "ideas")
    suite.check("empty ideas.chats with prefix files only prefixed rows",
                (rc, w.notes()), (0, {"imessage-po-self.md": "prefixed self loopback"}))

    # Age guard: old row under a new id is skipped and counted (default 7 days and custom max_age_days).
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"], "prefix": "idea:"})
    w.add_msg(1, "old resynced idea", from_me=1, when_ts=time.time() - 8 * 86400, guid="old-new-id")
    w.add_msg(1, "dateless idea", from_me=1, when_ts=0, guid="old-no-date")
    w.add_msg(1, "recent 3d idea", from_me=1, when_ts=time.time() - 3 * 86400, guid="recent-3d")
    for p in w.inbox.iterdir():
        p.unlink()
    rc, out, _ = w.run("open", "ideas")
    suite.check("old rows under new ids skipped and counted under default 7-day guard",
                (rc, "1 idea filed" in out, "2 skipped (too old)" in out, w.notes()),
                (0, True, True, {"imessage-recent-3d.md": "recent 3d idea"}))
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"], "max_age_days": 2})
    w.add_msg(1, "too old for 2d", from_me=1, when_ts=time.time() - 3 * 86400, guid="old-2d")
    w.add_msg(1, "fresh for 2d", from_me=1, when_ts=time.time() - 1 * 86400, guid="fresh-2d")
    for p in w.inbox.iterdir():
        p.unlink()
    rc, out, _ = w.run("open", "ideas")
    suite.check("custom max_age_days skips 3-day row and files 1-day row",
                (rc, "1 idea filed" in out, "1 skipped (too old)" in out, w.notes()),
                (0, True, True, {"imessage-fresh-2d.md": "fresh for 2d"}))

    # Guid ledger: re-synced message with same guid under a new ROWID is not filed twice even after Sparks moves the note;
    # and ledger caps at 5,000 guids.
    w.reset()
    w.run("open", "ideas")
    w.add_msg(1, "resynced same guid", from_me=1, when_ts=time.time() - 3600, guid="resync-guid-1")
    rc, _, _ = w.run("open", "ideas")
    suite.check("initial idea filed", (rc, w.notes()), (0, {"imessage-resync-guid-1.md": "resynced same guid"}))
    (w.inbox / "imessage-resync-guid-1.md").unlink()  # Sparks consumed the note
    w.add_msg(1, "resynced same guid", from_me=1, when_ts=time.time() - 3600, guid="resync-guid-1")
    rc, out, _ = w.run("open", "ideas")
    suite.check("same guid under new ROWID skipped by guid ledger after note removed",
                (rc, "0 ideas filed" in out, w.notes()), (0, True, {}))
    # Even after cursor reset (--backfill), ideas-guids.json still prevents re-filing resync-guid-1
    # (only the never-filed seed message m-guid-1 in self chat #1 is backfilled).
    w.cur.unlink()
    rc, out, _ = w.run("open", "ideas", "--backfill", "5")
    suite.check("backfill after cursor reset still skips guids in ledger",
                (rc, "imessage-resync-guid-1.md" not in w.notes(), w.notes()),
                (0, True, {"imessage-m-guid-1.md": "hello 1"}))
    # 5,000-guid cap: seed 5,000 guids, file 3 new -> oldest 3 evicted, 5,000 kept.
    w.guids.write_text(json.dumps({"guids": ["seed-%d" % i for i in range(5000)], "recent": []}), encoding="utf-8")
    for k in range(3):
        w.add_msg(1, "cap idea %d" % k, from_me=1, guid="cap-%d" % k)
    rc, _, _ = w.run("open", "ideas")
    saved = json.loads(w.guids.read_text(encoding="utf-8"))["guids"]
    suite.check("guid ledger keeps the last 5,000 filed guids",
                (rc, len(saved), saved[0], saved[-3:]), (0, 5000, "seed-3", ["cap-0", "cap-1", "cap-2"]))


def unjoined_cases(w: Ideas) -> None:
    """whatsapp-rig's G8, carried over: a row that is in no chat yet holds the cursor, for an hour, and defers --backfill."""
    w.reset()
    w.run("open", "ideas")
    before = json.loads(w.cur.read_text())["after"]
    late = w.add_msg(1, "joined later", guid="uj-late", joined=False)
    w.add_msg(1, "after it", guid="uj-after")
    for extra in (("--dry-run",), ()):
        rc, out, _ = w.run("open", "ideas", *extra)
        suite.check("a row in no chat holds the cursor and later ideas %s" % (extra,),
                    (rc, out.startswith("0 "), json.loads(w.cur.read_text())["after"], w.notes()), (0, True, before if extra else late - 1, {}))
    suite.check("the held cursor never falls below the old one", late - 1 >= before, True)
    w.cur.unlink()
    for extra in (("--dry-run",), ()):
        rc, out, _ = w.run("open", "ideas", "--backfill", "1", *extra)
        suite.check("a first-run backfill defers meanwhile %s" % (extra,), (rc, "backfill deferred" in out, w.cur.exists(), w.notes()),
                    (0, True, False, {}))
    rc, _, _ = w.run("open", "ideas")
    suite.check("a first run waits before it too", (rc, json.loads(w.cur.read_text())["after"]), (0, late - 1))
    w.sql("insert into chat_message_join values (987654, %d)" % late)
    suite.check("a row joined to a chat that is not there waits as well", w.run("open", "ideas")[1].startswith("0 "), True)
    w.sql("delete from chat_message_join where chat_id = 987654", "insert into chat_message_join values (1, %d)" % late)
    rc, _, _ = w.run("open", "ideas")
    suite.check("once it is in its chat both file", (rc, w.notes()),
                (0, {"imessage-uj-late.md": "joined later", "imessage-uj-after.md": "after it"}))
    w.empty()
    w.add_msg(1, "never joined", guid="uj-never", joined=False, when_ts=time.time() - 2 * 3600)
    w.add_msg(1, "still files", guid="uj-still")
    rc, _, _ = w.run("open", "ideas")
    suite.check("a row that never joins stops holding after an hour", (rc, w.notes()), (0, {"imessage-uj-still.md": "still files"}))


def deleted_cases(w: Ideas) -> None:
    """The newest message deleted is no rebuilt store."""
    w.reset()
    w.run("open", "ideas")
    row = w.add_msg(2, "theirs, deleted later", from_me=0)
    w.run("open", "ideas")
    w.sql("delete from message where ROWID = %d" % row, "delete from chat_message_join where message_id = %d" % row)
    rc, _, err = w.run("open", "ideas")
    suite.check("with no counter in the store the refusal says to wait", (rc, "wait for the next message" in err), (2, True))
    # AUTOINCREMENT's own table is the store's counter: stand one up beside a copy of the messages.
    w.sql("alter table message rename to old_message",
          "create table message (ROWID integer primary key autoincrement, guid text, date integer, is_from_me integer, text text, "
          "attributedBody blob, handle_id integer, is_sent integer, is_finished integer, error integer, item_type integer, "
          "associated_message_type integer, service text, account text)",
          "insert into message select * from old_message", "drop table old_message",
          "update sqlite_sequence set seq = %d where name = 'message'" % row)
    before = w.cur.read_text()
    rc, out, _ = w.run("open", "ideas")
    suite.check("with the store's counter the run goes on and the cursor stays", (rc, "0 ideas filed" in out, w.cur.read_text()), (0, True, before))
    w.sql("update sqlite_sequence set seq = %d where name = 'message'" % (row - 1))
    rc, _, err = w.run("open", "ideas")
    suite.check("a cursor past the counter is a rebuilt store", (rc, "the store was rebuilt — remove the cursor" in err), (2, True))


def own_words_cases(w: Ideas) -> None:
    """Only the owner's words: no spoofed SMS, no unsigned send of the rig's, no notice while the sign-offs do not read."""
    w.reset()
    w.run("open", "ideas")
    w.add_msg(1, "Free gift", from_me=0, service="SMS", guid="ow-spoof")
    w.add_msg(1, "own by sms", from_me=1, service="SMS", guid="ow-sms")
    w.add_msg(1, "own by sms", from_me=0, service="SMS", guid="ow-sms-in")
    w.add_msg(1, "own loopback", from_me=0, guid="ow-loop")
    rc, _, _ = w.run("open", "ideas")
    suite.check("an incoming SMS in the self chat files nothing", (rc, w.notes()),
                (0, {"imessage-ow-sms.md": "own by sms", "imessage-ow-loop.md": "own loopback"}))

    w.reset(ideas={"inbox": str(w.inbox), "chats": ["self", "#2"], "prefix": "idea:"})
    (w.config / "comms" / "signature").write_text("")
    w.run("open", "ideas")
    denied = w.run("open", "send", "--to", "#2", "refused words", FAKE_MODE="denied")[0]
    sent = [w.run("open", "send", "--to", "#2", t)[0] for t in ("robot says hello", "idea: robot prefixed")]
    suite.check("the unsigned sends go, one is refused", (denied, sent), (2, [0, 0]))
    kept = (w.state / "unsigned-sends.json").read_text()
    suite.check("the record holds no words, and no refused send", ("robot" in kept, len(json.loads(kept))), (False, 2))
    w.add_msg(2, "refused words", guid="un-typed")
    w.add_msg(2, "robot says hello", guid="un-later", when_ts=time.time() + 1200)
    w.sql("update message set guid = 'un-' || ROWID where guid = 'new'")
    rc, _, _ = w.run("open", "ideas")
    suite.check("the rig's unsigned sends file nothing; the owner's same words do", (rc, w.notes()),
                (0, {"imessage-un-typed.md": "refused words", "imessage-un-later.md": "robot says hello"}))
    (w.state / "unsigned-sends.json").write_text("{torn")
    suite.check("a torn record refuses ideas and an unsigned send",
                (w.run("open", "ideas")[0], w.run("open", "send", "--to", "#2", "x")[0]), (2, 2))

    notice = "a notice\n\n🎵 bot-loop · AI"
    for label, name, spoil in (("a dangling link", "signoffs", None), ("not UTF-8", "signoffs", b"\xff\xfe"), ("signature not UTF-8", "signature", b"\xff")):
        w.reset()
        w.run("open", "ideas")
        w.add_msg(1, notice, guid="so-bad")
        before, path = w.cur.read_text(), w.config / "comms" / name
        if spoil is None:
            path.symlink_to(w.root / "gone")
        else:
            path.write_bytes(spoil)
        rc, _, err = w.run("open", "ideas")
        suite.check("sign-offs that do not read (%s) refuse, cursor kept" % label, (rc, "does not read" in err, w.cur.read_text(), w.notes()),
                    (2, True, before, {}))
        suite.check("check says so (%s)" % label, "FAIL  the ideas inbox: comms/%s" % name in w.run("open", "check")[1], True)
        path.unlink()
    w.reset()
    rc, _, err = w.run("open", "ideas", RIG_SET='{"load_comms": "it raises X as it loads"}')
    suite.check("a comms that does not load refuses before a first run", (rc, "it raises X" in err, w.cur.exists()), (2, True, False))


def killed_case(w: Ideas) -> None:
    """A run that ends between two notes has the first in its ledger already."""
    w.reset()
    w.run("open", "ideas")
    w.add_msg(1, "first of two", guid="k-1")
    w.add_msg(1, "second of two", guid="k-2")
    rc = w.run("open", "ideas", RIG_DIES_AT="imessage-k-2.md")[0]
    w.empty()  # Sparks took the first note
    suite.check("a killed run leaves the first note's guid", (rc, json.loads(w.guids.read_text())["guids"]), (-9, ["k-1"]))
    rc, _, _ = w.run("open", "ideas")
    suite.check("the next run files the second alone", (rc, w.notes()), (0, {"imessage-k-2.md": "second of two"}))


def host_cases(w: Ideas) -> None:
    """`ideas.host` vs registry `roles.intake` (traps-overlay: role overrides key; closed refuses)."""
    w.reset()
    host_key = w.config / "wharf-runs" / "host"
    host_key.parent.mkdir(parents=True, exist_ok=True)
    host_key.write_text("this-box\n", encoding="utf-8")
    reg_orig = w.registry.read_text(encoding="utf-8")

    # No roles.intake -> ideas.host decides (skip on other host even when inbox is absent).
    w.set_ideas({"inbox": str(w.root / "unmounted-inbox"), "host": "other-box"})
    rc, out, _ = w.run("open", "ideas")
    suite.check("other host skips without touching inbox or cursor",
                (rc, "skipped:" in out, w.cur.exists()), (0, True, False))
    said = w.run("open", "check")[1]
    suite.check("check judges no inbox folder on another host", ("ok    the ideas inbox: skipped:" in said, "FAIL  the ideas" in said), (True, False))
    w.set_ideas({"inbox": str(w.inbox), "host": "this-box"})
    suite.check("matching host runs", w.run("open", "ideas")[0], 0)

    # roles.intake disagrees with ideas.host -> role wins (run, standby, skip, closed).
    base_reg = json.loads(reg_orig)
    w.reset()
    host_key.write_text("this-box\n", encoding="utf-8")
    w.set_ideas({"inbox": str(w.inbox), "host": "other-box"})
    w.registry.write_text(json.dumps({**base_reg, "roles": {"intake": ["this-box", "other-box"]}}), encoding="utf-8")
    rc, out, _ = w.run("open", "ideas")
    suite.check("roles.intake home overrides disagreeing ideas.host", (rc, out.startswith("first run")), (0, True))

    w.reset()
    host_key.write_text("this-box\n", encoding="utf-8")
    w.set_ideas({"inbox": str(w.inbox), "host": "this-box"})
    w.registry.write_text(json.dumps({**base_reg, "roles": {"intake": ["other-box", "this-box"]}}), encoding="utf-8")
    rc, out, _ = w.run("open", "ideas")
    suite.check("roles.intake standby overrides matching ideas.host",
                (rc, "skipped:" in out, "standby" in out, w.cur.exists()), (0, True, True, False))

    w.registry.write_text(json.dumps({**base_reg, "roles": {"intake": ["third-box"]}}), encoding="utf-8")
    rc, out, _ = w.run("open", "ideas")
    suite.check("roles.intake skip overrides matching ideas.host",
                (rc, "skipped:" in out, w.cur.exists()), (0, True, False))

    w.registry.write_text(json.dumps({**base_reg, "roles": {"intake": 123}}), encoding="utf-8")
    rc, _, err = w.run("open", "ideas")
    suite.check("roles.intake closed refuses rather than skipping", (rc, "closed" in err), (2, True))
    suite.check("a closed role fails check", "FAIL  the ideas inbox:" in w.run("open", "check")[1], True)
    w.registry.write_text(reg_orig, encoding="utf-8")


def closed_public_cases(w: Ideas) -> None:
    """When a confidential scope closes public chats (`hidden_by_book is None`), prefixed `ideas` refuses and keeps its cursor."""
    keyless = view.contact("Sam Sample", "acme", "Sam Sample")
    # 1. Both public and acme on the book; acme holds a keyless iMessage entry.
    w.reset("public", "acme")
    suite.check("closed-book setup sets initial cursor", w.run("open", "ideas")[0], 0)
    before = w.cur.read_text(encoding="utf-8")
    w.add_msg(2, "idea: closed book idea", from_me=1, guid="g-closed-book")
    w.add_msg(1, "self while closed", from_me=1, guid="g-closed-self")
    w.put_book("acme", [*view.BOOK["acme"], keyless])
    for extra in ((), ("--dry-run",)):
        rc, _, err = w.run("open", "ideas", *extra)
        suite.check("keyless scope book refuses prefixed ideas (%s) and keeps cursor" % (" ".join(extra) or "real"),
                    (rc, "closed to this caller" in err, "acme" in err, w.cur.read_text(encoding="utf-8"), w.notes()),
                    (2, True, False, before, {}))
    # First-run and --backfill also refuse without initializing ideas.json while closed.
    w.cur.unlink()
    for extra in ((), ("--backfill", "1")):
        rc, _, err = w.run("open", "ideas", *extra)
        suite.check("keyless scope book refuses first-run ideas (%s) without writing cursor" % (" ".join(extra) or "plain"),
                    (rc, "closed to this caller" in err, w.cur.exists(), w.notes()), (2, True, False, {}))
    w.cur.write_text(before, encoding="utf-8")
    # Without a prefix, self-only intake still runs because self chats stay open.
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"]}, on_book=True)
    rc, out, _ = w.run("open", "ideas", "--dry-run")
    suite.check("keyless scope book still allows prefix-free self-only ideas",
                (rc, "1 would file" in out, w.cur.read_text(encoding="utf-8")), (0, True, before))
    # Once acme's book is repaired, the waiting prefixed public idea and self idea both file.
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"], "prefix": "idea:"}, on_book=True)
    w.put_book("acme", view.BOOK["acme"])
    rc, _, _ = w.run("open", "ideas")
    suite.check("after repairing keyless scope book, waiting public idea files",
                (rc, w.notes()), (0, {"imessage-g-closed-book.md": "closed book idea",
                                      "imessage-g-closed-self.md": "self while closed"}))

    # 2. Public on the book, acme still on its old list (holding a person entry).
    w.reset("public", "acme")
    suite.check("unmigrated-scope setup sets initial cursor", w.run("open", "ideas")[0], 0)
    before = w.cur.read_text(encoding="utf-8")
    w.add_msg(2, "idea: unmigrated scope idea", from_me=1, guid="g-closed-old")
    w.put("public")
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"], "prefix": "idea:"}, on_book=True)
    rc, _, err = w.run("open", "ideas")
    suite.check("unmigrated scope old list beside public book refuses prefixed ideas and keeps cursor",
                (rc, "closed to this caller" in err, "acme" in err, w.cur.read_text(encoding="utf-8"), w.notes()),
                (2, True, False, before, {}))
    w.put("public", "acme")
    w.set_ideas({"inbox": str(w.inbox), "chats": ["self"], "prefix": "idea:"}, on_book=True)
    rc, _, _ = w.run("open", "ideas")
    suite.check("after migrating scope to book, waiting public idea files",
                (rc, w.notes()), (0, {"imessage-g-closed-old.md": "unmigrated scope idea"}))

    # 3. Public on its old list, acme on the book with a keyless entry.
    w.reset("acme")
    suite.check("old-public keyless-scope setup sets initial cursor", w.run("open", "ideas")[0], 0)
    before = w.cur.read_text(encoding="utf-8")
    w.add_msg(2, "idea: old public keyless scope idea", from_me=1, guid="g-closed-mixed")
    w.put_book("acme", [*view.BOOK["acme"], keyless])
    rc, _, err = w.run("open", "ideas")
    suite.check("old public beside keyless scope book refuses prefixed ideas and keeps cursor",
                (rc, "closed to this caller" in err, "acme" in err, w.cur.read_text(encoding="utf-8"), w.notes()),
                (2, True, False, before, {}))
    w.put_book("acme", view.BOOK["acme"])
    rc, _, _ = w.run("open", "ideas")
    suite.check("after repairing scope book beside old public, waiting public idea files",
                (rc, w.notes()), (0, {"imessage-g-closed-mixed.md": "old public keyless scope idea"}))


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="imessage-ideas-")).resolve()
    try:
        w = Ideas(root)
        for cases in (listed_cases, closed_public_cases, cursor_cases, unjoined_cases, deleted_cases, own_words_cases, killed_case,
                      filter_cases, host_cases):
            began = time.monotonic()
            cases(w)
            print("      %s: %.0f s" % (cases.__name__, time.monotonic() - began))
        said = "".join(w.said)
        state_text = "".join(p.read_text(encoding="utf-8") for p in w.state.glob("*.json")) if w.state.exists() else ""
        keys = [str(r["handles"]["imessage"]).rsplit(":", 1)[-1] for rows in view.BOOK.values() for r in rows]
        secrets = [x for x in suite.SECRETS if x != "40404"]
        suite.check("no output or state holds a number, an address, a chat's id or a key",
                    [x for x in (*secrets, *keys, view.SAM_MAIL) if x in said or x in state_text], [])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    return 1 if suite.failed else 0


if __name__ == "__main__":
    sys.exit(main())
