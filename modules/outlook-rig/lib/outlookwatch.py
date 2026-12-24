"""Outlook polling over a delta link per folder, idea intake and each account's job,
and the threads comms' reply call answers.

`o` is bin/outlook-rig's own namespace, set by its `watcher()` before any call here: one set of provider, custody and
refusal names, however that file was loaded."""
from __future__ import annotations

import datetime as dt
import hashlib
import heapq
import json
import math
import os
import platform
import plistlib
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
import urllib.parse as url
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from xml.parsers.expat import ExpatError

o: Any = None

# The ideas are read with these; replyTo is never selected (R13). An inbox message takes the plain metadata alone.
IDEA_FIELDS = ("id,conversationId,receivedDateTime,parentFolderId,isDraft,from,internetMessageHeaders,"
               "internetMessageId,subject,toRecipients,ccRecipients,bccRecipients")
# What Graph and Exchange name a delta token they no longer keep; a 410 says the same with no name.
DEAD_LINK = {"syncstatenotfound", "syncstateinvalid", "errorinvalidsyncstatedata", "resyncrequired"}
KEPT = 5000  # the newest filed ideas, and the newest acknowledged mail, that a replayed change is checked against
LATE = 7 * 86400  # seconds before the last good pass past which mail is old: it outlasts both of those lists
REPLY_MESSAGES = 10  # the newest of a thread a reply call reads
NOTES = 100  # idea notes one child writes, and the ledger then records, at a time
SKEW = 300  # seconds the mailbox's clock may run behind this host's
STALE = 2 * 3600  # seconds without a good pass, at one each 15 minutes, past which `check` calls the watch owed
CHANGES = {"changeType": "created", "$select": "id,receivedDateTime"}


# --- saved state: every file is a 0600 file of the account's own folder, read whole and checked before use ---

def _json(custody, name, default):
    if not os.path.lexists(custody.path(name)):
        return default
    custody.validate(name)  # a custody fault stays named as one
    try:
        return custody.read(name)
    except o.Refused:
        raise o.Refused(name + " does not read; repair it before retrying") from None


def _number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and value >= 0
    except OverflowError:  # a whole number too large for a float
        return False


def _cursor(custody, name):
    """The saved links, or None before a first run. `since` is that first run's (or a resync's) start: no mail older
    than it, less SKEW, is ever new. `ideas` is the same line for ideas, None while the account files none. `held` lists
    what stood in the ideas folder then or was filed from it since, so reading an old message there files nothing."""
    if not os.path.lexists(custody.path(name)):
        return None
    invalid = o.CursorRefused(custody.path(name), "invalid cursor; repair this file before retrying")
    custody.validate(name)
    try:
        doc = custody.read(name)
        folders = doc["folders"]
        good = (set(doc) == {"v", "host", "folders", "since", "ideas", "at"} and type(doc["v"]) is int and doc["v"] == 1
                and (doc["ideas"] is None or _number(doc["ideas"]))
                and _number(doc["since"]) and _number(doc["at"]) and doc["since"] <= doc["at"] <= time.time() + SKEW
                and set(folders) - {"ideas"} == ({"inbox", "sentitems"} if name == "cursor.json" else {"sentitems"}))
        for key, row in folders.items() if good else ():
            held = row.get("held", [])
            good = (good and set(row) == ({"id", "delta", "held"} if key == "ideas" else {"id", "delta"})
                    and isinstance(row["delta"], str) and row["delta"] and isinstance(held, list))
            for value in [row["id"], *held]:
                o.graph_id(value)
    except (o.Refused, KeyError, TypeError, AttributeError):
        raise invalid from None
    if not good:
        raise invalid
    if doc["host"] != _host(custody.c):
        raise o.CursorRefused(custody.path(name), "cursor belongs to another host")
    return doc


def _host(c):
    return c.common.host_name().lower()


def _ideas_state(custody):
    """What was filed. `live` is false for mail older than the last pass, backfilled or moved in later: its age is no
    filing lag."""
    doc = _json(custody, "ideas.json", {"v": 1, "filed": {}})
    rows = doc.get("filed")
    if type(doc.get("v")) is not int or doc["v"] != 1 or set(doc) != {"v", "filed"} or not isinstance(rows, dict):
        raise o.Refused("ideas.json has an invalid shape")
    for mid, row in rows.items():
        o.graph_id(mid)
        if (not isinstance(row, dict) or set(row) != {"at", "received", "copy", "live"}
                or not isinstance(row["copy"], str) or type(row["live"]) is not bool or not _number(row["at"]) or not _number(row["received"])):
            raise o.Refused("ideas.json has an invalid filing row")
    return doc


def _spool(custody):
    """New mail not yet shown: ids, a time and sender labels only, never a subject, a body or an address."""
    if not os.path.lexists(custody.path("spool.jsonl")):
        return []
    path = custody.validate("spool.jsonl")
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    except (ValueError, UnicodeError, RecursionError):
        raise o.Refused("spool.jsonl does not read; repair it before retrying") from None
    for row in rows:
        # A label was scrubbed by the comms of the day it was written: check its shape, never today's scrubber.
        if (not isinstance(row, dict) or set(row) != {"chat", "message", "at", "sender", "domain", "listed"}
                or not isinstance(row["chat"], str) or not re.fullmatch(r"#[1-9][0-9]{0,19}", row["chat"])
                or type(row["at"]) is not int or row["at"] < 0 or type(row["listed"]) is not bool
                or any(not isinstance(row[k], str) or len(row[k]) > 1000 or not row[k].isprintable()
                       for k in ("sender", "domain"))):
            raise o.Refused("spool.jsonl has an invalid shape")
        o.graph_id(row["message"])
    return rows


def _save_spool(custody, rows):
    custody.write_text("spool.jsonl", "".join(json.dumps(row, ensure_ascii=True) + "\n" for row in rows))


def _acknowledged(custody):
    """Mail already shown, oldest first: Graph replays a change and reports a message read, and neither is new mail."""
    doc = _json(custody, "spool-acks.json", {"v": 1, "messages": []})
    ids = doc.get("messages")
    if type(doc.get("v")) is not int or doc["v"] != 1 or set(doc) != {"v", "messages"} or not isinstance(ids, list):
        raise o.Refused("spool-acks.json has an invalid shape")
    return [o.graph_id(mid) for mid in ids]


# --- the ideas inbox: a folder that may sit on a mount that stalls, so only a child left behind ever touches it ---

_INBOX_PROBE = "import os, stat, sys; sys.exit(0 if stat.S_ISDIR(os.lstat(sys.argv[1]).st_mode) else 1)"


def _inbox_answers(raw, timeout=10.0):
    """An absolute real directory, never a link. A killed child stuck in the kernel may never exit: it is not waited on."""
    if not isinstance(raw, str) or not Path(raw).is_absolute():
        return False
    try:
        proc = subprocess.Popen([sys.executable, "-I", "-c", _INBOX_PROBE, raw], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except (OSError, ValueError):
        return False
    try:
        return proc.wait(timeout=timeout) == 0
    except subprocess.TimeoutExpired:
        proc.kill()
        return False


# Per note, as soon as it is dealt with: "custody", "same", "differs", "absent" (a check) or "written".
_INBOX_IO = r"""
import json, os, secrets, stat, sys
def answer(word):
    print(word, flush=True)
for n in json.load(sys.stdin):
    p, data = n["path"], n["text"].encode("utf-8", "replace")
    if os.path.lexists(p):
        st = os.lstat(p)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077:
            answer("custody")
            continue
        with open(p, "rb") as f:
            answer("same" if f.read() == data else "differs")
        continue
    if not n["write"]:
        answer("absent")
        continue
    tmp = os.path.join(os.path.dirname(p), "." + os.path.basename(p) + "." + secrets.token_hex(8))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as s:
            s.write(data)
            s.flush()
            os.fsync(s.fileno())
        os.utime(tmp, (n["mtime"], n["mtime"]))  # Sparks dates a written note by its mtime
        os.replace(tmp, p)
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)
    answer("written")
"""


def _inbox_io(notes, *, write, timeout=30.0):
    """Check or write the idea notes; a note already there with the same text is a crashed pass's own and is kept.
    Returns the notes that stand in the inbox now, and why the others do not ("" where a check found no fault or every
    note was written): a child that stopped partway still tells which it wrote."""
    if not notes:
        return [], ""
    rows = [dict(path=str(n.path), text=n.text, write=write, mtime=n.received) for n in notes]
    silent = "the ideas inbox did not answer"
    try:
        proc = subprocess.Popen([sys.executable, "-I", "-c", _INBOX_IO], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return [], silent
    why = ""
    try:
        out, _ = proc.communicate(json.dumps(rows).encode("utf-8"), timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        why = silent
        try:
            out, _ = proc.communicate(timeout=1)  # what it had answered; one stuck in the kernel is not waited on
        except subprocess.TimeoutExpired as exc:
            out = exc.output or b""
    answers = out.decode("ascii", "replace").split("\n")[:-1]
    if why or proc.returncode or len(answers) != len(rows):
        why = silent
    elif "custody" in answers:
        why = "idea note custody failed"
    elif "differs" in answers:
        why = "idea note already exists with different contents"
    return [note for note, word in zip(notes, answers) if word in ("same", "written")], why


def _ideas_config(reader):
    """The account's ideas block with its folder's id, or None. The folder is found by name or id at the mailbox's top
    level or directly under Inbox, and must be one folder of its own."""
    cfg = reader.acct.get("ideas")
    if not cfg:
        return None
    if not _inbox_answers(cfg.get("inbox")):
        raise o.Refused("ideas.inbox must be an existing absolute directory, not a link, that answers")
    prefix, name = cfg.get("prefix", "idea:"), cfg.get("label", "")
    if not isinstance(prefix, str) or not isinstance(name, str):
        raise o.Refused("ideas prefix and label must be text")
    found = set()
    for resource in ("me/mailFolders", "me/mailFolders/inbox/childFolders") if name else ():
        for rows in reader.pages(resource, {"$select": "id,displayName", "$top": "100"}):
            for row in rows:
                fid = o.graph_id(row.get("id") if isinstance(row, dict) else None)
                if name in (row.get("displayName"), fid):
                    found.add(fid)
    if name and (len(found) != 1 or found & (reader.hidden | {reader.sent, reader.folder("inbox")})):
        raise o.Refused("the ideas label must name one mail folder of its own, at the top level or directly under Inbox")
    return SimpleNamespace(inbox=Path(cfg["inbox"]), prefix=prefix, folder=found.pop() if found else "")


# --- one delta round per folder ---

def _link_ok(reader, link, folder):
    """Whether a next or delta link is Graph's own, for this folder: the token goes nowhere else. Graph spells the
    folder `mailFolders/<id>` or `mailfolders('<id>')`, and either kind of link carries either token (its docs)."""
    try:
        base, got = url.urlsplit(reader.eps["api"]), url.urlsplit(link)
        query = url.parse_qs(got.query, keep_blank_values=True)
    except (ValueError, AttributeError, TypeError):
        return False
    head, _, tail = got.path.partition(base.path)
    path = re.fullmatch(r"/(?:me|users/[^/]+|users\('[^/]+'\))/mailfolders(?:/([^/]+)|\('([^/]+)'\))"
                        r"/messages/(?:microsoft\.graph\.)?delta(?:\(\))?", tail, flags=re.IGNORECASE)
    tokens = [v for k in ("$deltatoken", "$skiptoken") for v in query.get(k, [])]
    return bool((got.scheme, got.netloc, got.fragment, head) == (base.scheme, base.netloc, "", "") and path
                and url.unquote(path[1] or path[2]) == folder and len(tokens) == 1 and tokens[0]
                and link.isprintable() and " " not in link)


def _round(reader, folder, saved, dead, *, one_page=False):
    """Follow a folder's delta link to its next one: ({id: received or None}, ids gone, the next link).

    With no saved link this is a first round, over all that stands in the folder. `dead(why)` makes the refusal that
    names the cursor file, for a saved link Graph no longer honours: the rig never starts over by itself."""
    if saved and not _link_ok(reader, saved, folder):
        raise dead("invalid cursor; repair this file before retrying")
    link = saved or (reader.eps["api"] + "/me/mailFolders/" + url.quote(folder, safe="") + "/messages/delta?"
                     + url.urlencode(CHANGES))
    seen, found, gone = set(), {}, set()
    while True:
        status, doc = reader.fetch(link, prefer=o.READ_PREFER + ", odata.maxpagesize=200")
        error = doc.get("error")
        inner = error.get("innerError", error.get("innererror")) if isinstance(error, dict) else None
        codes = {str(e.get("code", "")).lower() for e in (error, inner) if isinstance(e, dict)}
        if saved and (status == 410 or 400 <= status < 500 and codes & DEAD_LINK):
            raise dead("")
        if status != 200:
            raise o.Refused(f"Graph delta read failed (HTTP {status})")
        rows = doc.get("value")
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise o.Refused("Graph returned an invalid delta page")
        for row in rows:
            mid = o.graph_id(row.get("id"))
            if "@removed" in row:
                gone.add(mid)
            else:
                found[mid] = o.mail_stamp(row) if row.get("receivedDateTime") is not None else None
        more, last = doc.get("@odata.nextLink"), doc.get("@odata.deltaLink")
        if (more is None) == (last is None) or not _link_ok(reader, more or last, folder) or more in seen:
            raise o.Refused("Graph returned an unsafe or repeated delta link")
        if last or one_page:
            return found, gone, last
        seen.add(more)
        link = more


def _changes(reader, cursor, path, folders, floor, started, *, one_page):
    """Every folder's round, before anything is written: ({id: folder keys}, the folders' next links, the ids gone from
    Sent Items). `floor` is the time before which mail is old; for a folder's first round that is this pass's own
    start, `started`."""
    def dead(why):
        age = max(0.0, (time.time() - cursor["at"]) / 3600)
        return o.CursorRefused(path, why or f"Graph no longer honours the cursor ({age:.1f} hours old); nothing moved; "
                                     "--resync starts from now and prints the gap")

    changes, links, away = {}, {}, set()
    for key, folder in folders.items():
        row = cursor["folders"].get(key) if cursor else None
        if row and row["id"] != folder:
            if key != "ideas":
                raise dead("the mailbox's folder is not the cursor's; --resync starts from now and prints the gap")
            row = None  # another ideas folder was named: its first round files nothing that stood there
        found, gone, link = _round(reader, folder, row["delta"] if row else "", dead, one_page=one_page and not row)
        links[key] = dict(id=folder, delta=link)
        if row:
            held = set(row.get("held", ())) - gone
        else:  # what stood there before the pass; its link covers mail that came while it paged, so that is new now
            held = {mid for mid, stamp in found.items() if stamp is None or not _recent(stamp, started)}
        if key == "ideas":
            links[key]["held"] = sorted(held - gone)
        for mid, stamp in found.items():
            # A message read or moved shows as a change too: only one newer than the floor can be new here.
            if mid in held or key != "ideas" and stamp is not None and not _recent(stamp, floor):
                continue
            changes.setdefault(mid, set()).add(key)
        if key == "sentitems":
            away = gone
    return changes, links, away


def _filed_away(reader, away, last):
    """Which of the ids gone from Sent Items he sent since the last pass began and filed elsewhere: no round shows such
    a copy, only its removal. A removal has no date and a tidy-up can report thousands, so his own mail since that
    pass is listed instead of reading each; the listing leaves deleted mail out."""
    if not away:
        return []
    return [m["id"] for m in reader.messages(sender=reader.acct["address"], since=max(0, last - SKEW)) if m["id"] in away]


def _recent(stamp, floor):
    """The one test of new against old: SKEW early, so a mailbox clock that runs behind loses no mail."""
    return stamp >= (floor - SKEW) * 1000


def _backfill(reader, cfg, limit):
    """The newest `limit` ideas of Sent Items and the ideas folder, each stream read only as far as they reach."""
    if not cfg:
        return {}
    sent = reader.c.sent_message_ids(reader.acct, book=reader.book)
    streams = [reader.messages(folder=f, select=IDEA_FIELDS, expand=o.RIG_EXPAND)
               for f in (reader.sent, cfg.folder) if f]
    # One mail to himself is two messages: it counts once, and his sent copy, which keeps his words, stands for it.
    # `alone` holds the times of delivered copies picked before their sent one, a moment older, was met.
    picked, copies, alone = {}, {}, {}
    for m in heapq.merge(*streams, key=lambda m: -o.mail_stamp(m)):
        stamp = o.mail_stamp(m)
        if len(picked) >= limit and all(stamp < at - SKEW * 1000 for at in alone.values()):
            break
        if m["id"] in sent or _rig_sent(reader, m) or _idea_title(reader, m, cfg, put=True) is None:
            continue
        copy, mine = _copy_key(m), _own_words(reader, m)
        if copy and copy in copies:
            if not mine or copy not in alone:
                continue
            del picked[copies[copy]], alone[copy]
        elif len(picked) >= limit:
            continue
        elif copy and not mine and reader.from_own(m):
            alone[copy] = stamp
        picked[m["id"]] = {"ideas", "sentitems"}
        copies[copy] = m["id"]
        if len(picked) >= limit and not alone:
            break
    return picked


# --- what a changed message is ---

def _message(reader, mid, select, *, allowed=None):
    """A message by its immutable id as it stands now; None where it is gone, a draft, deleted or junk."""
    params = {"$select": select, **({"$expand": o.RIG_EXPAND} if select != o.META_FIELDS else {})}
    doc = reader.get("me/messages/" + url.quote(mid, safe=""), params, allowed=allowed, missing_ok=True)
    if doc is None:
        return None
    if o.mail_metadata(doc)["id"] != mid:
        raise o.Refused("Graph returned a mismatched message")
    return None if doc["isDraft"] or doc["parentFolderId"] in reader.hidden else doc


def _rig_sent(reader, m):
    """The rig's own mark on the owner's mail, which survives another host's send and a send log that failed."""
    props = m.get("singleValueExtendedProperties") or []
    if not isinstance(props, list) or any(not isinstance(p, dict) for p in props):
        raise o.Refused("Graph returned invalid message properties")
    marks = [(str(p.get("id", "")).lower() == o.RIG_PROPERTY.lower(), p.get("value")) for p in props]
    marks += [(name.lower() == "x-regatta-rig", value.strip()) for name, value in o.mail_headers(m)]
    return reader.from_own(m) and any(named and value == o.RIG_NAME for named, value in marks)


def _people(m):
    """Every recipient's address, None for one Graph names without an address."""
    out = []
    for field in ("toRecipients", "ccRecipients", "bccRecipients"):
        rows = m.get(field) or []
        if not isinstance(rows, list):
            raise o.Refused("Graph returned invalid recipients")
        for row in rows:
            box = row.get("emailAddress") if isinstance(row, dict) else None
            address = box.get("address") if isinstance(box, dict) else None
            out.append(address if isinstance(address, str) and address else None)
    return out


def _own_words(reader, m):
    """The owner's own sent mail, in Sent Items or moved on from there: such a copy has no transport headers to prove
    its sender, only the mailbox's own `from`."""
    return reader.own_sent(m) or reader.from_own(m) and not o.mail_headers(m)


def _after_prefix(subject, prefix):
    """The subject past the prefix, in any letter case, or None. Folding case can change a text's length, so the cut is
    found on the subject itself."""
    want = prefix.casefold()
    for n in range(1, len(subject) + 1) if want else ():
        folded = subject[:n].casefold()
        if folded == want:
            return subject[n:].strip()
        if len(folded) >= len(want):
            break
    return None


def _idea_title(reader, m, cfg, *, put):
    """R8, the owner's own act: Sent to himself alone, Sent with the prefix (cut here), or, for a message the ideas
    folder reported (`put`), put in that folder. None for any other, and for one the account's read rule does not let a
    session read."""
    subject = "" if m.get("subject") is None else m["subject"]
    if not isinstance(subject, str):
        raise o.Refused("Graph returned an invalid subject")
    subject, mine = subject.strip(), _own_words(reader, m)
    if mine:
        cut = _after_prefix(subject, cfg.prefix)
        if cut is not None:
            return cut
        people, own = _people(m), reader.c._addr_key(reader.acct["address"])
        if people and all(a and reader.c._addr_key(a) == own for a in people):
            return subject
    if not put or not cfg.folder or m["parentFolderId"] != cfg.folder:
        return None
    return subject if mine or reader.discoverable(m, False) else None


def _copy_key(m):
    """One mail to himself is two messages (sent and delivered): their shared Message-ID, hashed, files it once."""
    value = m.get("internetMessageId")
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest() if isinstance(value, str) and value.strip() else ""


def _note(reader, mid, cfg, *, put):
    m = _message(reader, mid, IDEA_FIELDS + ",body")
    title = _idea_title(reader, m, cfg, put=put) if m else None
    if title is None:
        return None  # deleted, moved or no longer readable since its metadata was read
    scrubbed = not _own_words(reader, m)  # his own words stay as he wrote them
    title = o.mail_text(title, reader.c, scrubbed=scrubbed) or "Mail idea"
    body = o.mail_text(o.mail_body(m), reader.c, multiline=True, scrubbed=scrubbed)
    text = f"# {title}\n\n{o.MAIL_DATA}\n\n" + "\n".join("> " + line for line in body.splitlines()) + "\n"
    # A Graph id holds `/` and differs by case alone, which a Mac's disk folds: the name is its hash.
    name = f"outlook-rig-{hashlib.sha256(mid.encode()).hexdigest()[:40]}.md"
    # A date before 1970, as imported mail may carry, is a time the ledger's reader refuses.
    received = max(0.0, float(o.mail_stamp(m)) / 1000)
    return SimpleNamespace(id=mid, path=cfg.inbox / name, text=text, copy=_copy_key(m), received=received)


def _prepare(reader, changes, cfg, filed, known, floor, ideas_floor):
    """Read each changed message by its id: (idea notes, new mail). Nothing is written yet. Mail he sent before
    `ideas_floor` is no idea, whatever mark it gets now."""
    sent = reader.c.sent_message_ids(reader.acct, book=reader.book) if cfg else ()
    copies = {row["copy"] for row in filed.values()} - {""}
    # `alone` holds notes of delivered copies of his own mail: his sent copy, met later in this pass, takes their place.
    notes, fresh, alone = [], [], {}
    for mid, keys in changes.items():
        idea = cfg and mid not in filed and mid not in sent and keys & {"sentitems", "ideas"}
        new = "inbox" in keys and mid not in known
        m = _message(reader, mid, IDEA_FIELDS if idea else o.META_FIELDS) if idea or new else None
        if m is None:
            continue
        if new and m["parentFolderId"] != reader.sent and not reader.from_own(m) and _recent(o.mail_stamp(m), floor):
            fresh.append(m)
        put, copy, mine = "ideas" in keys, _copy_key(m), _own_words(reader, m)
        if (not idea or _rig_sent(reader, m) or _idea_title(reader, m, cfg, put=put) is None
                or copy in copies and not (mine and copy in alone)
                or not put and not _recent(o.mail_stamp(m), ideas_floor)):
            continue
        note = _note(reader, mid, cfg, put=put)
        if note:
            if copy in alone:
                notes.remove(alone.pop(copy))
            notes.append(note)
            copies |= {copy} - {""}
            if copy and not mine and reader.from_own(m):
                alone[copy] = note
    for part in _parts(notes):
        _, why = _inbox_io(part, write=False)
        if why:
            raise o.Refused(why)
    return notes, fresh


def _parts(notes):
    """One child's 30 seconds cover a few notes, never a whole backfill's."""
    return [notes[i:i + NOTES] for i in range(0, len(notes), NOTES)]


# --- the verbs ---

def _reader(c, account_id, verb, *, dry_run):
    caller, book, acct = o.resolve_account(c, account_id, "read")
    # One host files an account's ideas too: another host's ledger would file them again.
    for asked, granted in (("watch", "watches"), ("ideas", "files ideas"))[:1 if verb == "watch" else 2]:
        verdict = str(c.decide(book, caller, asked, acct["id"]))
        if verdict != granted:
            raise o.Refused(verdict)
    return o.MailReader(c, acct["id"], refresh=not dry_run)


def _was_on(reader, m, address):
    """Whether `address` wrote a message or stands in its To or Cc, by Graph's own fields: a sent copy has no headers."""
    rows = [m.get("from"), *(m.get("toRecipients") or []), *(m.get("ccRecipients") or [])]
    found = [(r.get("emailAddress") or {}).get("address") for r in rows if isinstance(r, dict)]
    return reader.c._addr_key(address) in {reader.c._addr_key(a) for a in found if isinstance(a, str)}


def _reply_rows(reader, thread, chat):
    """The message to answer and what of its thread both the caller may read and the one being answered was on, or None
    where nothing is to be answered: the owner wrote last, or the newest message is unreadable here, automatic or
    without one From."""
    messages = sorted(reader.messages(thread, select=o.META_FIELDS + ",toRecipients,ccRecipients"), key=o.age)
    newest = messages[-1] if messages else None
    if newest is None or not reader.matches(newest, chat) or o.automatic_mail(reader, newest):
        return None
    try:
        if o.reserved(reader, thread):
            return None
    except o.Refused as exc:
        raise reader.c.NoCall(str(exc)) from None  # a damaged record ends the replies, not the watch
    address = reader.c.one_from(o.mail_headers(newest))
    if address is None:
        return None
    rows, seen = [], [m for m in messages if reader.matches(m, chat) and (m is newest or _was_on(reader, m, address))]
    for m in seen[-REPLY_MESSAGES:]:
        doc = o.full_message(reader, m, chat)  # a failed read ends the pass, its links kept
        if doc is None and m is newest:
            return None
        if doc is not None:
            sent = doc["parentFolderId"] == reader.sent and not o.mail_headers(doc)  # from a send-as alias too
            role = "owner" if sent or _own_words(reader, doc) else "contact" if reader.sender(doc)[0] else "unknown"
            try:
                attached = bool(o.attachment_ids(reader, doc["id"]))
            except o.Refused:
                attached = True  # a listing that fails is no reason to stop the pass: the call is told to be careful
            try:
                # The book's name for a contact is the owner's own, and the text goes to that contact.
                sender = "self" if role == "owner" else reader.from_name(doc)
                with reader.c.mail_cpu(o.Refused("a message took too long to read")):
                    rows.append({**o.mail_row(reader, doc), "role": role, "sender": sender, "attached": attached})
            except o.Refused:
                return None  # a body that cannot be shown is never answered as if it were empty
    return newest["id"], rows


def _answer(reader, refs):
    """comms' reply calls over the pass's new mail, `refs` being its threads' `#N`. The caller holds watch.lock."""
    c, acct, chosen = reader.c, reader.acct, {}
    if not refs or not acct.get("playbook"):
        return {}
    if not hasattr(c, "reply_calls") or not hasattr(c, "sign"):
        print("outlook-rig: no reply calls: comms here predates them", file=sys.stderr)
        return {}
    o.send_settings()

    def renew():
        """The book as it stands now: the owner may have switched the replies off since the pass began. That alone ends
        the calls; a token that does not refresh, or a book caught half written, fails the pass, its links kept."""
        try:
            now = o.resolve_account(c, acct["id"], "read")[2]
        except o.Refused as exc:
            raise c.closed_account(exc) from None
        c.same_account(acct, now)
        reader.authorize()

    def read(thread):
        renew()
        found = _reply_rows(reader, thread, refs[thread])
        if found is None:
            return None
        chosen[thread] = found[0]
        return found[1]

    def send(thread, text):
        try:
            renew()
            return o.reply(c, acct["id"], chat=refs[thread], text=text, reader=reader, answers=chosen[thread])
        except (o.Refused, c.Refused, OSError) as exc:
            code = 3 if isinstance(exc, o.Unproved) else 2
            print("outlook-rig: a reply %s: %s" % ("may have gone" if code == 3 else "was not made", o.scrub(exc)),
                  file=sys.stderr)
            return code

    return c.reply_calls(reader.book, reader.caller, acct, list(refs), read=read, send=send)


def _pass(reader, *, dry_run, resync, backfill, ideas_only):
    custody, name = reader.custody, "ideas-cursor.json" if ideas_only else "cursor.json"
    cursor = _cursor(custody, name)
    if cursor and backfill and not resync:
        raise o.Refused("--backfill is for a first run or --resync only")
    cfg, started = _ideas_config(reader), time.time()
    saved = None if resync else cursor
    folders = {} if ideas_only else {"inbox": reader.folder("inbox")}
    folders["sentitems"] = reader.sent
    if cfg and cfg.folder:
        folders["ideas"] = cfg.folder
    since = saved["since"] if saved else started
    # Later than `since` once the watch is old: a mark on mail shown long ago makes it a change, never new mail.
    floor = max(since, saved["at"] - LATE) if saved else started
    # Every page is read before any write. A dry run with no cursor proves the road on one page of each folder.
    changes, links, away = _changes(reader, saved, custody.path(name), folders, floor, started, one_page=dry_run)
    last = saved["at"] if saved else started
    # Ideas switched on for a running watch start at its last good pass: what he sent since is his to file, older is not.
    ideas_since = None if not cfg else saved["ideas"] if saved and saved["ideas"] is not None else last
    for mid in _filed_away(reader, away, last) if cfg else ():
        changes.setdefault(mid, set()).add("sentitems")
    if resync:
        gap = dt.datetime.fromtimestamp(cursor["at"], dt.timezone.utc).isoformat() if cursor else "unknown"
        print(f"resync gap: {gap} to {dt.datetime.now(dt.timezone.utc).isoformat()}; read that interval in the mailbox")
    if backfill:
        for mid, keys in _backfill(reader, cfg, backfill).items():
            changes.setdefault(mid, set()).update(keys)
    ideas = _ideas_state(custody)
    acks = [] if ideas_only else _acknowledged(custody)
    known = set(acks)
    spool = [] if ideas_only else [row for row in _spool(custody) if row["message"] not in known]
    known |= {row["message"] for row in spool}
    notes, fresh = _prepare(reader, changes, cfg, ideas["filed"], known, floor, max(floor, ideas_since or 0))
    c, acct, book, replies = reader.c, reader.acct, reader.book, {}
    waiting = c.list_drafts(acct, status="waiting", book=book)
    drafts = [] if ideas_only else [(row["n"], o.draft_status(reader, row)) for row in waiting]
    drafts = [(n, status) for n, status in drafts if status != "waiting"]
    if dry_run:
        print(f"would file {len(notes)} ideas, spool {len(fresh)} new mail, reconcile {len(drafts)} drafts; cursor kept")
        return 0
    for part in _parts(notes):
        written, why = _inbox_io(part, write=True)
        # What was written is recorded before a fault stops the pass: Sparks may take a note before the next one.
        for note in written:
            ideas["filed"][note.id] = dict(at=time.time(), received=note.received, copy=note.copy,
                                           live=_recent(note.received * 1000, last))
        ideas["filed"] = dict(sorted(ideas["filed"].items(), key=lambda pair: pair[1]["at"])[-KEPT:])
        if written:
            custody.write("ideas.json", ideas)
        if why:
            raise o.Refused(why)
    if "ideas" in links:
        links["ideas"]["held"] = sorted({*links["ideas"]["held"], *(note.id for note in notes), *(
            mid for mid, keys in changes.items() if "ideas" in keys and mid in ideas["filed"])})
    if not ideas_only:
        refs = reader.refs(sorted(fresh, key=o.mail_stamp))
        for m in fresh:
            listed, sender, domain = reader.sender(m)
            spool.append(dict(chat=refs[m["conversationId"]], message=m["id"], at=math.ceil(o.mail_stamp(m)),
                              sender=o.mail_text(sender, c), domain=o.mail_text(domain, c), listed=listed))
        for n, status in drafts:
            c.update_draft_status(acct, int(n), status, book=book)
        c.refresh_card(acct, book=book)
        # Before the spool: a message it holds is no longer new to the pass that repeats this one after a failure.
        replies = _answer(reader, {m["conversationId"]: refs[m["conversationId"]] for m in sorted(fresh, key=o.mail_stamp)})
        _save_spool(custody, spool)
    custody.write(name, dict(v=1, host=_host(c), folders=links, since=since, ideas=ideas_since,
                             at=max(started, since)))  # last: a failed pass repeats
    made, sent = replies.get("drafted", 0), replies.get("sent", 0)
    print(f"{len(notes)} ideas filed, {len(fresh)} new mail, {made} drafts made, "
          f"{sum(status == 'sent' for _, status in drafts) + sent} sent, {len(waiting) - len(drafts) + made} waiting")
    return 0


def watch(c, account_id, *, dry_run=False, resync=False, backfill=0, ideas_only=False):
    if not 0 <= backfill <= KEPT:
        raise o.Refused(f"backfill must be between 0 and {KEPT}")
    reader = _reader(c, account_id, "ideas" if ideas_only else "watch", dry_run=dry_run)
    try:
        with reader.exclusive(wait=False, dry_run=dry_run):
            return _pass(reader, dry_run=dry_run, resync=resync, backfill=backfill, ideas_only=ideas_only)
    except o.LockBusy as exc:
        # A send or chats --new that overlaps the timer is no failed pass: the next tick runs it.
        if os.environ.get("OUTLOOK_RIG_SCHEDULED") != "1":
            raise
        print(f"outlook-rig: {exc}; this scheduled pass is skipped", file=sys.stderr)
        return 0


def _on_watch_host(c, acct, what, verb):
    """A pass saves on its own host alone: anywhere else an empty answer would read as the account's."""
    host = str(acct.get("watch") or "").strip().lower()
    if host != _host(c):
        raise o.Refused(f"{what} on the account's watch host ({host or 'none set'}); run {verb} there")


def lag_report(c, account_id):
    caller, book, acct = o.resolve_account(c, account_id, "read")
    verdict = str(c.decide(book, caller, "ideas", acct["id"]))
    if verdict != "files ideas":
        raise o.Refused(verdict)
    _on_watch_host(c, acct, "the filed ideas are", "ideas --report")
    rows = [r for r in _ideas_state(o.Custody(c, caller, acct))["filed"].values() if r["at"] >= time.time() - 7 * 86400]
    lags = sorted(max(0.0, (r["at"] - r["received"]) / 60) for r in rows if r["live"])
    old = f", {len(rows) - len(lags)} of older mail not counted" if len(rows) > len(lags) else ""
    print(f"7d ({len(rows)} filed{old}): " + (
        f"p90 {lags[math.ceil(len(lags) * .9) - 1]:.1f} min (target <= 20 min)" if lags
        else "no lag to report" if rows else "no ideas filed"))
    return 0


def new_mail(c, account_id, *, limit=20, unlisted=False, json_out=False):
    """`chats --new`: show the spool's mail once, newest first, each message judged again by the book of now."""
    if not 1 <= limit <= 500:
        raise o.Refused("limit must be between 1 and 500")
    caller, _, acct = o.resolve_account(c, account_id, "read")
    # A read-only caller can list live mail but cannot consume another scope's spool.
    if not c.own(caller, acct) or caller.kind == "mixed" or caller.confidential and not c.is_conf(acct):
        raise o.Refused("the spool belongs to the account's own scope")
    _on_watch_host(c, acct, "the spool lives", "chats --new")
    reader = o.MailReader(c, acct["id"])
    with reader.exclusive(wait=False):
        custody = reader.custody
        acks, shown, kept = _acknowledged(custody), [], []
        seen = set(acks)
        for row in sorted(_spool(custody), key=lambda r: r["at"], reverse=True):
            if row["message"] in seen:
                continue
            if len(shown) >= limit:
                kept.append(row)
                continue
            m = _message(reader, row["message"], o.META_FIELDS)
            if m is None:
                continue  # deleted or in Junk: off the list with no receipt, so it is new if he puts it back
            if unlisted and reader.sender(m)[0]:
                kept.append(row)
            else:
                shown.append(m)
        refs = reader.refs(shown[::-1])
        o.emit_mail([dict(chat=refs[m["conversationId"]], at=math.ceil(o.mail_stamp(m)), sender=reader.sender(m)[1],
                          domain=reader.sender(m)[2], listed=reader.sender(m)[0]) for m in shown], json_out)
        sys.stdout.flush()  # an output that cannot be written consumes nothing
        # The receipts go first: a spool that then fails to rewrite shows nothing twice.
        custody.write("spool-acks.json", dict(v=1, messages=(acks + [m["id"] for m in reversed(shown)])[-KEPT:]))
        _save_spool(custody, kept)
    return 0


# --- the account's job: one standing 15-minute poll, on launchd or wharf-runs' systemd-launchctl ---

LABEL = "dev.regatta.outlook-rig.watch."
AGENTS = "Library/LaunchAgents"
LOGIN_DIRS = ("CLAUDE_CONFIG_DIR", "REGATTA_HOME")  # where a plugin install's job finds the core and comms


def _run(argv, *, env=None, cwd=None, timeout=30):
    try:
        return subprocess.run(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise o.Refused("job helper unavailable or timed out") from None


def _launcher(common):
    override = os.environ.get("OUTLOOK_RIG_LAUNCHCTL")
    if override:
        return override
    if platform.system() == "Darwin":
        return "launchctl"
    tool = common.tool("systemd-launchctl")
    if not tool or not os.access(tool, os.X_OK):
        raise o.Refused("systemd-launchctl is required on a Linux node")
    return str(tool)


def _here():
    return Path(__file__).resolve().parent.parent / "bin/outlook-rig"


def _checkout():
    """Whether this copy sits in a checkout of the repository, linked worktrees included, and is no plugin install."""
    return os.path.lexists(_here().parents[3] / ".git")


def _main_tool():
    """The main checkout's tool, which a branch cannot change under a job; a plugin install runs its own copy."""
    here = _here()
    if not _checkout():
        return here
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        out = subprocess.run(["git", "-C", str(here.parents[3]), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             capture_output=True, stdin=subprocess.DEVNULL, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        out = None
    if out is None or out.returncode:
        raise o.Refused("the main checkout could not be found")  # never a job on a worktree's copy
    shared = Path(os.fsdecode(out.stdout).rstrip("\n"))
    return shared.parent / "modules/outlook-rig/bin/outlook-rig" if shared.name == ".git" else here


def _same_tool(main):
    here = _here().parent.parent
    return all((main.parent.parent / rel).is_file() and (here / rel).read_bytes() == (main.parent.parent / rel).read_bytes()
               for rel in ("bin/outlook-rig", "lib/find_core.py", "lib/outlookwatch.py"))


def _job_folder(c, caller, book, acct):
    """R24: the folder the job stands in is what decides its scope; no flag names one."""
    home, _, _, projects = c.comms_state.resolve_roots(book=book)
    if "public" in acct["scopes"]:
        return home
    scope = acct.get("_file") or next(iter(acct["scopes"]), "")
    folder = c.anchor_checkout(scope, caller.reg, projects_dir=projects, config_dir=c.config_root())
    if folder is None:
        raise o.Refused("the account's job checkout is missing")
    return folder


def _job_env(c):
    env = {"HOME": str(Path.home()), "PATH": os.environ.get("OUTLOOK_RIG_JOB_PATH") or
           "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
           "REGATTA_CONFIG": str(c.config_root()), "REGATTA_STATE": str(c.state_root()),
           "CLAUDE_UNATTENDED": "1", "REGATTA_UNATTENDED": "1", "OUTLOOK_RIG_SCHEDULED": "1"}
    if not _checkout():
        # A plugin install finds the core and comms through its installer's own login dir; never a pin to a cache
        # folder an update leaves behind. The dry run below proves the result before the job is loaded.
        env.update({k: os.environ[k] for k in LOGIN_DIRS if os.environ.get(k)})
    return env


def _runs(python, env):
    """Whether an installed job's interpreter still starts, at a version the rig runs on: an upgrade can break one whose
    file stands."""
    try:
        return _run([python, "-I", "-c", "import sys; sys.exit(sys.version_info < (3, 9))"], env=env).returncode == 0
    except o.Refused:
        return False


def _job_definition(c, caller, book, acct, custody, installed=None, *, checking=False):
    """The job as it should stand. An installed one keeps its PATH, and its interpreter while that still runs: a check
    from another shell is no drift. Nor is a check (`checking`) of a plugin's job from another login dir; an install
    takes the login dir it is run from."""
    log, env, python = str(custody.state / "watch.log"), _job_env(c), sys.executable
    saved = (installed or {}).get("EnvironmentVariables")
    saved = {k: v for k, v in saved.items() if isinstance(v, str)} if isinstance(saved, dict) else {}
    if not os.environ.get("OUTLOOK_RIG_JOB_PATH") and saved.get("PATH", "").strip():
        env["PATH"] = saved["PATH"]
    if checking and saved and not _checkout():
        env = {**{k: v for k, v in env.items() if k not in LOGIN_DIRS}, **{k: saved[k] for k in LOGIN_DIRS if saved.get(k)}}
    args = (installed or {}).get("ProgramArguments")
    if (isinstance(args, list) and args and isinstance(args[0], str) and os.path.isabs(args[0])
            and os.path.isfile(args[0]) and os.access(args[0], os.X_OK) and (args[0] == python or _runs(args[0], env))):
        python = args[0]
    return {"Label": LABEL + custody.paths["key"],
            "ProgramArguments": [python, str(_main_tool()), "watch", "--account", acct["id"]],
            "StartInterval": 900, "WorkingDirectory": str(_job_folder(c, caller, book, acct)),
            "EnvironmentVariables": env, "StandardOutPath": log, "StandardErrorPath": log,
            **c.common.launchd_session_keys(c.common.launchd_domain())}


def _dry_child(job, same):
    """Run the job's own pass as a dry run, from its folder and in its environment: only a child can tell whether that
    environment finds the core and comms, and the folder's scope, the token and every link are proved with it. It runs
    the job's own tool, whose checkout holds the core and comms it will load; this copy only while the two differ."""
    env = {k: v for k, v in job["EnvironmentVariables"].items() if k != "OUTLOOK_RIG_SCHEDULED"}
    python, tool, *rest = job["ProgramArguments"]
    done = _run([python, tool if same else str(_here()), *rest, "--dry-run"], env=env, cwd=job["WorkingDirectory"], timeout=600)
    if done.returncode:
        sys.stdout.write(done.stderr)  # the child scrubbed it, and kept a cursor's path whole
        raise o.Refused("the watch's dry run failed under the job's environment")


def _logbook(c, env, *, probe=False):
    lines, why = c.common.config_read("helm/logbook-repo")
    if why:
        raise o.Refused("helm/logbook-repo could not be read")
    if not lines or len(lines) != 1 or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", lines[0]):
        raise o.Refused("helm/logbook-repo is required for job failures")
    repo, gh = lines[0], shutil.which("gh", path=env["PATH"])
    if not gh:
        raise o.Refused("gh is missing from the job PATH")
    if probe:
        for args, expected in ((["auth", "status"], None), (["api", "repos/" + repo, "--jq", ".has_issues"], "true"),
                               (["api", "repos/" + repo, "--jq", ".permissions.push"], "true"),
                               (["api", "repos/" + repo + "/labels/bug", "--jq", ".name"], "bug")):
            result = _run([gh, *args], env=env)
            if result.returncode or expected is not None and result.stdout.strip() != expected:
                raise o.Refused("job logbook auth, repository or bug label check failed")
        _report_head(gh, repo, env)
    return gh, repo


def _report_head(gh, repo, env):
    result = _run([gh, "api", "repos/" + repo + "/commits/HEAD", "--jq", ".sha"], env=env)
    if result.returncode or not re.fullmatch(r"[0-9a-f]{40}", result.stdout.strip()):
        raise o.Refused("job logbook needs an initial commit for its reporting lock")
    return result.stdout.strip()


@contextmanager
def _report_lock(gh, repo, env):
    """One reporter at a time across every host: GitHub creates a ref atomically. A held ref is never stolen or
    expired, and `ambiguous` keeps it: after a crash or an unclear answer an owner reconciles it."""
    ref, sha = "regatta/locks/outlook-rig-report", _report_head(gh, repo, env)
    if _run([gh, "api", "repos/" + repo + "/git/refs", "--method", "POST", "-f", "ref=refs/" + ref, "-f", "sha=" + sha],
            env=env).returncode:
        raise o.Refused("job logbook reporting lock held or unavailable")
    attempt = SimpleNamespace(ambiguous=False)
    try:
        yield attempt
    finally:
        if not attempt.ambiguous and _run([gh, "api", "repos/" + repo + "/git/refs/" + ref, "--method", "DELETE"],
                                          env=env).returncode:
            raise o.Refused("job logbook reporting lock could not be released")


def report_failure(c, code):
    """A failed standing pass becomes one open issue, titled by the rig alone: no account or mail enters it."""
    title = "outlook-rig watch failed"
    try:
        env = _job_env(c)
        env["PATH"] = os.environ.get("PATH", env["PATH"])  # the running job's own
        gh, repo = _logbook(c, env)
        with _report_lock(gh, repo, env) as attempt:
            # The REST list, not a search: an index lags a create the last reporter has just made.
            listed = _run([gh, "api", "repos/" + repo + "/issues?state=open&labels=bug&per_page=100", "--paginate",
                           "--jq", ".[].title"], env=env)
            if listed.returncode:
                raise o.Refused("job logbook lookup failed")
            if title in listed.stdout.splitlines():
                return
            body = (f"Outlook's scheduled watch failed on {o.scrub(_host(c))} (exit {code}). Run outlook-rig check there; "
                    "a job whose account has left the book is removed with outlook-rig install --unschedule --account ID.")
            attempt.ambiguous = True  # a timeout or a nonzero exit cannot prove GitHub rejected the create
            if _run([gh, "issue", "create", "--repo", repo, "--title", title, "--label", "bug", "--body", body],
                    env=env).returncode:
                raise o.Refused("job logbook create failed")
            attempt.ambiguous = False
    except (o.Refused, ValueError, OSError):
        o.say("outlook-rig: could not report the failed watch to the logbook", "stderr")


def _plist(path):
    if not os.path.lexists(path):
        return None
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077:
        raise o.Refused("watch plist custody failed")
    try:
        data = plistlib.loads(path.read_bytes())
    # plistlib's whole family: a torn or deep file, a <date> without its Z (AttributeError), a <key> outside a dict.
    except (ValueError, plistlib.InvalidFileException, ExpatError, RecursionError, AttributeError, IndexError):
        raise o.Refused("watch plist does not read") from None
    if not isinstance(data, dict):
        raise o.Refused("watch plist has an invalid shape")
    return data


def _write_plist(path, payload):
    tmp = path.parent / f".{path.name}.{secrets.token_hex(8)}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _polls(state):
    """Loaded, and on Linux with its timer active: a loaded unit whose timer stopped never runs."""
    return state.returncode == 0 and (platform.system() == "Darwin" or bool(
        re.search(r"^\s*timer = active\s*$", state.stdout, flags=re.MULTILINE)))


def _gone(state):
    """The launcher knows no such job. Any other failure, such as a systemctl that did not answer, proves nothing."""
    return state.returncode != 0 and "Could not find service" in state.stderr


def _loaded(state):
    if state.returncode and not _gone(state):
        raise o.Refused("the launcher did not say whether the watch job is loaded")
    return state.returncode == 0


def _running(state):
    return state.returncode == 0 and bool(re.search(r"\bpid = [1-9][0-9]*|state = running", state.stdout))


def _wait_unloaded(lc, target):
    deadline = time.monotonic() + 30  # a successful bootout may leave the job registered a while
    for _ in range(30):
        if _gone(_run([lc, "print", target])):
            return
        if time.monotonic() >= deadline:
            break
        time.sleep(1)
    raise o.Refused("watch job did not unload before the wait limit")


def _bootstrap(lc, target, path):
    for attempt in range(2):
        if _run([lc, "bootstrap", target.rsplit("/", 1)[0], str(path)]).returncode == 0:
            if _polls(_run([lc, "print", target])):
                return
            raise o.Refused("watch job readiness could not be verified")
        if attempt == 0:
            time.sleep(1)
    raise o.Refused("watch job bootstrap failed")


def _restore(lc, target, path, before, loaded):
    """Put the previous job back. A launcher that timed out may have loaded or unloaded one, so clear and verify."""
    try:
        _run([lc, "bootout", target])  # an absent job makes this fail: the wait below is the proof
    except o.Refused:
        pass
    _wait_unloaded(lc, target)
    if before is None:
        path.unlink(missing_ok=True)
    elif not path.exists() or path.read_bytes() != before:
        _write_plist(path, before)
    if loaded:
        if before is None:
            raise o.Refused("previous watch job could not be reloaded")
        _bootstrap(lc, target, path)
    elif not _gone(_run([lc, "print", target])):
        raise o.Refused("previous watch job state could not be verified")


def _replace_job(custody, lc, target, path, wanted):
    """Swap the job in while no pass or send runs; any failure puts the previous one back, or says it could not."""
    with custody.lock("watch.lock", wait=False):
        # The proofs above can outlast a timer tick: look again under the lock every pass takes.
        state, current = _run([lc, "print", target]), _plist(path)
        loaded = _loaded(state)
        if _polls(state) and current == wanted:
            print("ok    identical loaded watch job kept")
            return 0
        if _running(state):
            raise o.Refused("watch job is running; update it after the pass ends")
        log = custody.validate("watch.log", create=True)
        if not os.path.lexists(log):
            custody.write_text("watch.log", "")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.parent.is_symlink():
            raise o.Refused("LaunchAgents must be a real directory")
        before = path.read_bytes() if current is not None else None
        try:
            if loaded and _run([lc, "bootout", target]).returncode:
                raise o.Refused("watch job bootout failed")
            _wait_unloaded(lc, target)
            _write_plist(path, plistlib.dumps(wanted))
            _bootstrap(lc, target, path)
        except BaseException as exc:  # cq: broad-except Ctrl-C too: the old job is already out, so it is put back first
            try:
                _restore(lc, target, path, before, loaded)
            except (o.Refused, OSError) as rollback:
                raise o.Refused("watch job replacement failed; rollback could not be verified; "
                                "run install --schedule --check") from rollback
            restored = "previous job restored" if loaded else "previous unloaded state restored"
            if not isinstance(exc, (o.Refused, OSError)):
                print("outlook-rig: watch job replacement stopped; " + restored, file=sys.stderr)
                raise
            raise o.Refused("watch job replacement failed; " + restored) from exc
    print("ok    watch job installed, every 15 minutes")
    return 0


def _agents():
    agents = Path.home() / AGENTS
    if agents.is_symlink():
        raise o.Refused("LaunchAgents must be a real directory")
    return agents


def _remove_job(c, lc, label, path):
    """Whether there was a job or a plist to remove."""
    _plist(path)
    found, target = os.path.lexists(path), c.common.launchd_domain() + "/" + label
    state = _run([lc, "print", target])
    if _running(state):  # stopped in its work it can leave the logbook's lock held, or a note with no record
        raise o.Refused("watch job is running; unschedule it after the pass ends")
    if _loaded(state):
        found = True
        if _run([lc, "bootout", target]).returncode:
            raise o.Refused("watch job bootout failed")
        _wait_unloaded(lc, target)  # the plist goes only once the job is gone
    path.unlink(missing_ok=True)
    return found


def _attended(c, caller):
    """A job changes only on a person's own act: the absence of an unattended marker proves none."""
    if (c.common.unattended_caller() or os.environ.get("OUTLOOK_RIG_SCHEDULED") or not caller.attended
            or os.environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")):
        raise o.Refused("an unattended caller cannot change the watch job")


def _guarded(c, lc, path):
    guard = c.common.tool("jobguard.py")
    if not guard:
        raise o.Refused("wharf-runs jobguard.py is required")
    if _run([sys.executable, str(guard), "check", lc, str(path), "--timed"]).returncode:
        raise o.Refused("jobguard refused the watch job's location")


def _holders(book, wanted):
    """The book's files that hold this account id, closed entries too (None among them is the shared book); None where
    the book does not read whole."""
    if book.get("torn_registry") or book.get("shared_error") or book.get("scope_errors"):
        return None
    return {row[0] for row in book.get("labels", ()) if len(row) == 3 and row[1:] == ("accounts", wanted)}


def _jobs_of(key, wanted):
    """This rig's jobs whose plist runs the watch of that account id, whatever their labels, and the plists that do not
    read, which may be another account's: ([(label, path)], [file name])."""
    matches, unread = [], []
    for path in sorted(_agents().glob(LABEL + "*.plist")):
        label = path.name[:-len(".plist")]
        try:
            doc = _plist(path) or {}
        except (o.Refused, OSError):
            unread.append(path.name)
            continue
        args = doc.get("ProgramArguments")
        if (doc.get("Label") == label and isinstance(args, list) and len(args) >= 3 and all(isinstance(a, str) for a in args)
                and args[-3:-1] == ["watch", "--account"] and key(args[-1]) == wanted):
            matches.append((label, path))
    return matches, unread


def _old_jobs(c, book, acct, label):
    """The jobs an account left under another label when it moved between the shared book and a scope's file, and the
    plists that do not read. Only where no other file holds the id: held twice, it may be another account's job."""
    key = c.comms_state.name_key
    wanted = key(acct["id"])
    if len(_holders(book, wanted) or ()) != 1:
        return [], []
    matches, unread = _jobs_of(key, wanted)
    return [(old, path) for old, path in matches if old != label], unread


def _say_unread(names):
    for name in names:
        print(f"owed  {name} does not read, so whether it is a job of this account was not checked")


def _unschedule(c, lc, book, acct, custody, label, path):
    """Remove the account's job, and the one its move between the shared book and a scope's file left under its old
    label."""
    _guarded(c, lc, path)
    # The lock every pass takes, so a tick that starts now skips; where no pass ever ran there is none to take.
    with custody.lock("watch.lock", wait=False) if os.path.lexists(custody.path("watch.lock")) else nullcontext():
        found = _remove_job(c, lc, label, path)
        old_jobs, unread = _old_jobs(c, book, acct, label)
        for old_label, old_path in old_jobs:  # it runs this account's watch, so it takes this lock
            _guarded(c, lc, old_path)
            found = _remove_job(c, lc, old_label, old_path) or found
    print("ok    watch job removed" if found else "ok    no watch job was installed")
    _say_unread(unread)
    holders = _holders(book, c.comms_state.name_key(acct["id"]))
    if holders is None:
        print("owed  comms' book does not read whole, so a job this account left under another label was not looked for")
    elif None in holders and acct.get("_file"):  # said of the shared book alone: another scope's file may be hidden
        print("owed  the shared book holds this id too, so a job under its label there was not looked for; "
              "remove that entry and run this again")
    else:
        return 1 if unread else 0
    return 1


def _stale_job(c, account_id, refused):
    """The one job left by an account that has left the book, found by what its plist runs, since its label is keyed by
    the account. An id any entry still holds, seen by this caller or not, keeps the first refusal: a hidden
    confidential account reads exactly as an absent one, and its job is never this caller's to remove. Returns its
    label, its path and the plists that do not read."""
    key = c.comms_state.name_key
    caller, wanted = c.caller_scope(), key(account_id) if account_id else ""
    if not wanted or caller.kind == "torn":
        raise refused
    book = c.load_book(reg=caller.reg, torn_reg=False)
    if _holders(book, wanted) != set():
        raise refused
    matches, unread = _jobs_of(key, wanted)
    if not matches:
        _say_unread(unread)
        raise refused
    if len(matches) > 1:
        raise o.Refused(f"{len(matches)} watch jobs name this account; remove them by hand")
    return (*matches[0], unread)


def _install(c, account_id, *, unschedule, check, dry_run):
    changing = not check and not dry_run
    if changing:
        _attended(c, c.caller_scope())
    lc, caller = _launcher(c.common), None
    try:
        # Off a berth a job can still be removed: that is where a leftover one stands, as logout's token does.
        caller, book, acct = o.resolve_account(c, account_id, "read", berth=not unschedule)
    except o.Refused as exc:
        if not unschedule or str(exc) != "no such account":
            raise
        label, path, unread = _stale_job(c, account_id, exc)
    if platform.system() != "Darwin" and _run([lc, "manager"]).returncode:
        raise o.Refused("systemd-launchctl: no user manager")
    if caller:
        custody = o.Custody(c, caller, acct)
        label = LABEL + custody.paths["key"]
        path = _agents() / (label + ".plist")
    if unschedule and caller:
        return _unschedule(c, lc, book, acct, custody, label, path)
    if changing:
        _guarded(c, lc, path)
    if unschedule:
        _remove_job(c, lc, label, path)
        print("ok    watch job of an account no longer in the book removed")
        _say_unread(unread)
        return 1 if unread else 0
    if _old_jobs(c, book, acct, label)[0]:
        raise o.Refused("a watch job stands under the label this account had before it moved in the book; "
                        "run install --unschedule, then --schedule")
    wanted = _job_definition(c, caller, book, acct, custody, installed=_plist(path), checking=check)
    same = _same_tool(Path(wanted["ProgramArguments"][1]))
    _dry_child(wanted, same)
    _logbook(c, wanted["EnvironmentVariables"], probe=True)
    target = c.common.launchd_domain() + "/" + label
    if check:
        ready = _polls(_run([lc, "print", target])) and _plist(path) == wanted
        print("ok    watch dry run under the job's environment, and the logbook")
        print("ok    main checkout tool" if same else "owed  main checkout tool differs")
        print("ok    watch job loaded" if ready else "owed  watch job missing, inactive or differs")
        return 0 if same and ready else 1
    if dry_run:
        print("would install the watch job every 15 minutes" + ("" if same else "; main checkout differs"))
        return 0
    if not same:
        raise o.Refused("the main checkout's outlook-rig differs; land this branch before installing")
    return _replace_job(custody, lc, target, path, wanted)


def install(c, account_id, *, schedule=False, unschedule=False, check=False, dry_run=False):
    try:
        if unschedule and (schedule or check or dry_run) or check and dry_run or not (schedule or unschedule or check or dry_run):
            raise o.Refused("choose --schedule [--check|--dry-run] or --unschedule")
        return _install(c, account_id, unschedule=unschedule, check=check, dry_run=dry_run)
    except (o.Refused, c.Refused, OSError) as exc:
        print("FAIL  schedule: " + o.refusal(exc))
        return 1


def left_job(c, caller, book, acct):
    """`check`'s lines for the account's jobs that no pass can serve: one where this host does not watch it or may not
    hold it, and one under the label it had before it moved in the book. It asks for no token, berth or link: such a job
    outlives them all, and fails every 15 minutes."""
    who, lines = o.scrub(acct["id"]), []
    try:
        label = LABEL + o.Custody(c, caller, acct).paths["key"]
    except o.Refused:  # no salt on this host: no job was ever installed here
        return []
    why = ("this is not the account's watch host" if str(acct.get("watch") or "").strip().lower() != _host(c)
           else "this host is no berth of the account's scope" if c.is_conf(acct) and not c.on_berth(acct, caller.reg) else "")
    if why and os.path.lexists(Path.home() / AGENTS / (label + ".plist")):
        lines.append(f"owed  {who}: a watch job stands here, but {why}; install --unschedule --account {who}")
    if not (Path.home() / AGENTS).is_symlink() and _old_jobs(c, book, acct, label)[0]:
        lines.append(f"owed  {who}: a watch job stands under the label this account had before it moved in the book; "
                     f"install --unschedule --account {who}, then --schedule on its watch host")
    return lines


def check_state(c, caller, book, acct):
    """`check`'s lines for one account's saved state and, on its watch host, its job. Reads only."""
    who, lines = o.scrub(acct["id"]) + ": ", []
    try:
        custody = o.Custody(c, caller, acct)
        passed = None
        for name in ("cursor.json", "ideas-cursor.json"):
            cursor = _cursor(custody, name)
            if cursor:
                passed = cursor["at"] if name == "cursor.json" else passed
                lines.append(f"ok    {who}{name} {max(0.0, (time.time() - cursor['at']) / 3600):.1f} hours old")
        _ideas_state(custody)
        _spool(custody)
        _acknowledged(custody)
        o.reservations(SimpleNamespace(custody=custody))
        label = LABEL + custody.paths["key"]
        if str(acct.get("watch") or "").strip().lower() != _host(c):
            return True, lines  # left_job looks for one that still stands
        ideas = acct.get("ideas")
        if ideas and not _inbox_answers(ideas.get("inbox")):
            raise o.Refused("ideas.inbox must be an existing absolute directory, not a link, that answers")
        doc = _plist(_agents() / (label + ".plist"))
        state = _run([_launcher(c.common), "print", c.common.launchd_domain() + "/" + label])
        if not _polls(state) or doc != _job_definition(c, caller, book, acct, custody, installed=doc, checking=True):
            return False, lines + [f"owed  {who}watch job missing, inactive or differs; install --schedule --check"]
        # A loaded job may fail every pass. One just installed, over an old cursor too, has as long for its first.
        installed = os.lstat(_agents() / (label + ".plist")).st_mtime
        age = time.time() - (passed or installed)
        if min(age, time.time() - installed) > STALE:
            return False, lines + [f"owed  {who}watch job loaded, but no pass has finished for {age / 3600:.1f} hours; "
                                   f"watch --dry-run --account {who[:-2]} gives the reason, or, for a pass that "
                                   f"fails as it writes, {o.state_path(custody.state / 'watch.log')}"]
        return True, lines + [f"ok    {who}watch job loaded"]
    except (o.Refused, c.Refused, OSError) as exc:
        return False, lines + [f"FAIL  {who}watch state: " + o.refusal(exc)]
