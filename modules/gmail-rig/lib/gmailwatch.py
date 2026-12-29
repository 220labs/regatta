"""Gmail polling, idea intake, account jobs, and the threads comms' reply call answers."""
from __future__ import annotations

import datetime as dt
import email.utils
import fcntl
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
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Iterator, Mapping
from xml.parsers.expat import ExpatError

import gmaillib as g

REPLY_MESSAGES = 10  # the newest of a thread a reply call reads
LATE = 7 * 86400  # seconds before the last pass past which mail is not answered: an import brings years-old messages
HISTORY_FIELDS = "history(id,messagesAdded/message(id,threadId),labelsAdded(message(id,threadId),labelIds)),nextPageToken,historyId"


class LockBusy(g.Refused):
    """Another pass or a send holds the account's watch.lock."""


class CursorRefused(g.Refused):
    def __init__(self, reader: g.MailReader, name: str, reason: str) -> None:
        super().__init__(reason + ": CURSOR_FILE")
        self.path = _path(reader, name)


def refusal_text(exc: Exception, comms: ModuleType | None) -> str:
    text = g.scrub_text(str(exc), comms)
    if isinstance(exc, CursorRefused) and re.fullmatch(r"[a-f0-9]{16}", exc.path.parent.name):
        # The HMAC directory is an identifier, not a phone number. Keep it copyable while
        # scrubbing the configured root, which may itself hold personal text.
        path = g.scrub_text(str(exc.path.parent.parent), comms) + "/" + exc.path.parent.name + "/" + exc.path.name
        return text.replace("CURSOR_FILE", path)
    return text


def _rel(reader: g.MailReader, path: Path) -> str | None:
    return path.relative_to(reader.paths["anchor"]).as_posix() if reader.paths["anchor"] else None


def _path(reader: g.MailReader, name: str) -> Path:
    return reader.paths["token_path"].parent / name


def _faults(reader: g.MailReader, path: Path) -> list[str]:
    return g._custody_faults_file(path, stop_at=reader.paths["stop_st"],
                                  anchor=reader.paths["anchor"], rel=_rel(reader, path))


def _json(reader: g.MailReader, name: str, default: Any) -> Any:
    path = _path(reader, name)
    return g._read_custody_json(path, name, stop_at=reader.paths["stop_st"],
                                anchor=reader.paths["anchor"], rel=_rel(reader, path)) if os.path.lexists(path) else default


def _save(reader: g.MailReader, name: str, doc: dict[str, Any]) -> None:
    path = _path(reader, name)
    g._atomic_write_json(path, doc, stop_at=reader.paths["stop_st"],
                         anchor=reader.paths["anchor"], rel=_rel(reader, path))


def _atomic_bytes(path: Path, payload: bytes, mtime: float | None = None) -> None:
    """The caller validates the directory and existing leaf before replacing it."""
    tmp = path.parent / ("." + path.name + "." + secrets.token_hex(8))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if mtime is not None:
            os.utime(tmp, (mtime, mtime))  # Sparks dates a written note by its mtime
        os.replace(tmp, path)
    finally:
        if os.path.lexists(tmp):
            tmp.unlink()


@contextmanager
def _lock(reader: g.MailReader, dry_run: bool = False) -> Iterator[None]:
    owner = (os.getpid(), threading.get_ident())
    if getattr(reader, "_watch_lock_owner", None) == owner:
        yield
        return
    path = _path(reader, "watch.lock")
    if not os.path.lexists(path) and dry_run:
        yield
        return
    if not dry_run:
        if reader.paths["anchor"]:
            g._ensure_anchor_exclude(reader.paths["anchor"])
        g._ensure_dir_0700(path.parent, stop_at=reader.paths["stop_st"])
    if os.path.lexists(path) and _faults(reader, path):
        raise g.Refused("watch.lock custody failed")
    fd = os.open(path, (os.O_RDONLY if dry_run else os.O_RDWR | os.O_CREAT) | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077:
            raise g.Refused("watch.lock custody failed")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LockBusy("another pass holds the account's watch.lock") from None
        reader._watch_lock_owner = owner
        try:
            yield
        finally:
            del reader._watch_lock_owner
    finally:
        os.close(fd)


class _DryReader(g.MailReader):
    def get(self, resource: str, params: Mapping[str, Any], *, missing_ok: bool = False) -> dict[str, Any] | None:
        import urllib.parse
        url = self.eps["mail_url"] + "/" + resource + "?" + urllib.parse.urlencode(params, doseq=True)
        status, doc = g._http_get_json(url, self.token["access_token"], is_local=self.eps["api_local"],
                                      commslib=self.comms, timeout=g._timeout_seconds(self.env), require_object=True)
        if status == 404 and missing_ok:
            return None
        if status != 200:
            raise g.Refused(f"Gmail dry read failed (HTTP {status}); check the account before retrying")
        return doc


def _reader(comms: ModuleType, account_id: str, *, dry_run: bool = False, verb: str = "watch",
            env: Mapping[str, str] | None = None) -> g.MailReader:
    caller, book, acct = g.resolve_account(comms, account_id, "read", env)
    verdict = str(comms.decide(book, caller, verb, acct["id"]))
    if verdict != {"watch": "watches", "ideas": "files ideas"}[verb]:
        raise g.Refused(verdict)
    if verb == "ideas":
        # One host files an account's ideas: another host's ledger would file them again.
        watching = str(comms.decide(book, caller, "watch", acct["id"]))
        if watching != "watches":
            raise g.Refused(watching)
    reader = object.__new__(_DryReader if dry_run else g.MailReader)
    reader.comms, reader.caller, reader.book, reader.acct, reader.env = comms, caller, book, acct, env
    reader.eps = g.resolve_endpoints(env)
    reader.paths = g.custody_paths(comms, caller, acct, env=env)
    reader.require_compose, reader.truncated = False, False
    p = reader.paths
    client = g._read_custody_json(p["client_path"], "client.json", stop_at=p["stop_cfg"],
                                  anchor=p["anchor"], rel=p["rel_client"])
    if not isinstance(client.get("client_id"), str) or not client["client_id"].strip():
        raise g.Refused("client.json missing client_id; run gmail-rig client set")
    if "client_secret" in client and not isinstance(client["client_secret"], str):
        raise g.Refused("client.json has an invalid client_secret; run gmail-rig client set")
    reader.token = g._read_custody_json(p["token_path"], "token.json", stop_at=p["stop_st"],
                                       anchor=p["anchor"], rel=p["rel_token"])
    g._validate_token_claims(reader.token, g.mailbox_tag(p["salt"], acct, comms),
                             g._host_name(comms.common), require_compose=False)
    if dry_run and (not isinstance(reader.token.get("access_token"), str) or not reader.token["access_token"].strip()):
        raise g.Refused("token.json missing a usable access token; run check before the dry run")
    if dry_run and g._parse_expires_at(reader.token.get("expires_at")) <= time.time() + 60:
        raise g.Refused("token needs refresh; run check before the dry run")
    return reader


def _cursor(reader: g.MailReader, name: str) -> dict[str, Any] | None:
    doc = _json(reader, name, None)
    if doc is None:
        return None
    if (set(doc) != {"v", "host", "history_id", "at"} or type(doc["v"]) is not int or doc["v"] != 1
            or not isinstance(doc["history_id"], str) or not re.fullmatch(r"[1-9][0-9]*", doc["history_id"])
            or type(doc["at"]) not in (int, float) or not math.isfinite(doc["at"]) or not 0 <= doc["at"] <= time.time() + 300):
        raise CursorRefused(reader, name, "invalid cursor; repair this file before retrying")
    if doc["host"] != g._host_name(reader.comms.common):
        raise CursorRefused(reader, name, "cursor belongs to another host")
    return doc


def _history(reader: g.MailReader, cursor: dict[str, Any], name: str,
             idea_label: str = "") -> tuple[str, dict[str, tuple[str, bool]]]:
    page, pages, changes = "", set(), {}
    while True:
        params = {"startHistoryId": cursor["history_id"], "historyTypes": ["messageAdded", "labelAdded"],
                  "maxResults": 500, "fields": HISTORY_FIELDS}
        if page:
            params["pageToken"] = page
        doc = reader.get("history", params, missing_ok=True)
        if doc is None:
            age = max(0, (time.time() - cursor["at"]) / 3600)
            raise CursorRefused(reader, name, f"provider no longer honours the cursor ({age:.1f} hours old); --resync prints the gap")
        newest = doc.get("historyId")
        if not isinstance(newest, str) or not re.fullmatch(r"[1-9][0-9]*", newest) or int(newest) < int(cursor["history_id"]):
            raise g.Refused("Gmail returned an invalid history id")
        rows = doc.get("history", [])
        if not isinstance(rows, list):
            raise g.Refused("Gmail returned invalid history")
        for row in rows:
            if not isinstance(row, dict):
                raise g.Refused("Gmail returned invalid history")
            for field in ("messagesAdded", "labelsAdded"):
                events = row.get(field, [])
                if not isinstance(events, list):
                    raise g.Refused("Gmail returned invalid history events")
                for event in events:
                    msg = event.get("message") if isinstance(event, dict) else None
                    if not isinstance(msg, dict):
                        raise g.Refused("Gmail returned invalid history message")
                    mid, tid = g._mail_id(msg.get("id")), g._mail_id(msg.get("threadId"))
                    if field == "labelsAdded":
                        labels = event.get("labelIds", [])
                        if not isinstance(labels, list) or any(not isinstance(x, str) for x in labels):
                            raise g.Refused("Gmail returned invalid history labels")
                        # Trash, a star or any other label on old mail is no new idea.
                        if not idea_label or idea_label not in labels:
                            continue
                    if mid in changes and changes[mid][0] != tid:
                        raise g.Refused("Gmail returned inconsistent history threads")
                    changes[mid] = (tid, field == "messagesAdded" or changes.get(mid, (None, False))[1])
        page = doc.get("nextPageToken", "")
        if not page:
            return newest, changes
        if not isinstance(page, str) or page in pages:
            raise g.Refused("Gmail returned a repeated or invalid history page")
        pages.add(page)


def automatic_mail(reader: g.MailReader, message: Mapping[str, Any]) -> bool:
    """R25, checked before a reply is drafted or sent. An unattended caller leaves more alone (comms' `machine_mail`)."""
    if not reader.caller.attended:
        if not hasattr(reader.comms, "machine_mail"):
            raise g.Refused("comms here predates the unattended reply rule: update comms; nothing sent")
        if reader.comms.machine_mail(g._mail_headers(message)):
            return True
    if reader.comms.one_from(g._mail_headers(message)) == reader.comms._addr_key(reader.acct["address"]):
        return True
    for name, value in g._mail_headers(message):
        key, val = name.lower(), value.strip().lower()
        if (key == "auto-submitted" and val != "no" or key == "list-id"
                or key == "precedence" and val in ("bulk", "list", "junk")):
            return True
    return False


def _reservations(reader: g.MailReader) -> dict[str, float]:
    attempts = _json(reader, "replies.json", {"v": 1, "threads": {}})
    if (type(attempts.get("v")) is not int or attempts["v"] != 1 or set(attempts) != {"v", "threads"}
            or not isinstance(attempts.get("threads"), dict)
            or any(not isinstance(k, str) or not re.fullmatch(r"[a-fA-F0-9]+", k)
                   or type(v) not in (int, float) or not math.isfinite(v) or v < 0
                   for k, v in attempts["threads"].items())):
        raise g.Refused("replies.json has an invalid shape")
    return attempts["threads"]


def _reserved(reader: g.MailReader, tid: str) -> bool:
    """R25: whether the thread had an unattended reply attempt in the last day."""
    rows = _reservations(reader)
    return tid in rows and time.time() - rows[tid] < 86400


def _reserve(reader: g.MailReader, tid: str) -> None:
    """Before the provider is called: an interrupted or unproved attempt cannot be repeated."""
    now = time.time()
    _save(reader, "replies.json", {"v": 1, "threads": {
        **{k: v for k, v in _reservations(reader).items() if now - v < 7 * 86400}, tid: now}})


def cmd_reply(comms: ModuleType, account_id: str, *, chat: str, text: str, dry_run: bool = False) -> int:
    """Serialize unattended reply attempts, including drafts and unproved sends (R25)."""
    chat = chat.strip()
    if not re.fullmatch(r"#[1-9][0-9]*", chat):
        raise g.Refused("reply --chat takes #N")
    if not text or not text.strip():
        raise g.Refused("text is required")
    started = time.monotonic()
    g._timeout_seconds(os.environ)
    g._send_wait_seconds(os.environ)
    caller, book, acct = g._resolve_write_account(comms, account_id, os.environ)
    if not hasattr(comms, "sign"):  # before any dry run or reservation, as gmaillib's cmd_reply: "would send" never promises what the send refuses
        raise g.Refused("comms here predates the robot's signature: update comms; nothing sent")
    reader = g._reader_for_context(comms, caller, book, acct, os.environ)
    with _lock(reader, dry_run):
        tid = reader.refs([], chat)
        thread = reader.thread(tid)
        inbound = [m for m in thread["messages"] if not reader.own_sent(m)]
        if not inbound:
            if not dry_run:
                g._log_send_safe(comms, acct, verb="reply", road="auto", exit_code=2, started=started,
                                 caller=caller, book=book, env=os.environ)
            raise g.Refused("no inbound message in chat")
        reader.may_answer(thread)
        if automatic_mail(reader, inbound[-1]):
            raise g.Refused("automatic, bulk or own mail is never answered")
        if _reserved(reader, tid) and not caller.attended:
            raise g.Refused("this thread already had an unattended reply attempt in the last day")
        if not dry_run and not caller.attended:
            _reserve(reader, tid)
        return g._reply_selected(reader, tid, inbound[-1], text=text, dry_run=dry_run, started=started)


_INBOX_PROBE = "import os, stat, sys; sys.exit(0 if stat.S_ISDIR(os.lstat(sys.argv[1]).st_mode) else 1)"


def _inbox_answers(raw: object, timeout: float = 10.0) -> bool:
    """An absolute real directory, never a link, judged by lstat in a child left behind if a mount hangs.

    An alarm cannot bound a stat stuck in the kernel, and a killed child stuck there may never exit,
    so it is never waited on after its timeout."""
    if not isinstance(raw, str) or not Path(raw).is_absolute():
        return False
    try:
        proc = subprocess.Popen([sys.executable, "-I", "-c", _INBOX_PROBE, raw], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return False
    try:
        return proc.wait(timeout=timeout) == 0
    except subprocess.TimeoutExpired:
        proc.kill()
        return False


# Every read and write of an idea note runs here, in a child: the probe above answered once, and a
# mount that stalls afterwards would hang the pass while it holds watch.lock, which sends now take
# too (traps-portable: an alarm cannot bound a call stuck in the kernel). Per note it answers
# "custody", "same", "differs", "absent" (a check) or "written".
_INBOX_IO = r"""
import json, os, secrets, stat, sys
out = []
for n in json.load(sys.stdin):
    p, data = n["path"], n["text"].encode("utf-8")
    if os.path.lexists(p):
        st = os.lstat(p)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077:
            out.append("custody")
            continue
        with open(p, "rb") as f:
            out.append("same" if f.read() == data else "differs")
        continue
    if not n["write"]:
        out.append("absent")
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
    out.append("written")
json.dump(out, sys.stdout)
"""


def _inbox_io(notes: list[dict[str, Any]], timeout: float = 30.0) -> list[str]:
    """Check (write False) or write (write True) idea notes in a child left behind if the inbox hangs."""
    if not notes:
        return []
    try:
        proc = subprocess.Popen([sys.executable, "-I", "-c", _INBOX_IO], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        raise g.Refused("the ideas inbox did not answer") from None
    try:
        out, _ = proc.communicate(json.dumps(notes).encode("utf-8"), timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()  # never waited on: a child stuck in the kernel may never exit
        raise g.Refused("the ideas inbox did not answer") from None
    try:
        answers = json.loads(out)
    except ValueError:
        answers = None
    if proc.returncode or not isinstance(answers, list) or len(answers) != len(notes):
        raise g.Refused("the ideas inbox did not answer")
    if "custody" in answers:
        raise g.Refused("idea note custody failed")
    if "differs" in answers:
        raise g.Refused("idea note already exists with different contents")
    return answers


def _ideas_config(reader: g.MailReader) -> tuple[Path, str, str] | None:
    cfg = reader.acct.get("ideas")
    if not cfg:
        return None
    raw = cfg.get("inbox")
    if not _inbox_answers(raw):
        raise g.Refused("ideas.inbox must be an existing absolute directory, not a link, that answers")
    prefix, label = cfg.get("prefix", "idea:"), cfg.get("label", "")
    if not isinstance(prefix, str) or not isinstance(label, str):
        raise g.Refused("ideas prefix and label must be text")
    label_id = ""
    if label:
        labels = reader.get("labels", {"fields": "labels(id,name)"}).get("labels")
        if not isinstance(labels, list) or any(not isinstance(r, dict) for r in labels):
            raise g.Refused("Gmail returned invalid labels")
        matches = [r.get("id") for r in labels if r.get("name") == label or r.get("id") == label]
        if len(matches) != 1 or not isinstance(matches[0], str):
            raise g.Refused("ideas label does not resolve uniquely")
        label_id = matches[0]
    return Path(raw), prefix, label_id


def rig_sent(reader: g.MailReader, msg: Mapping[str, Any]) -> bool:
    """Provider-held provenance survives another host or a failed local send log."""
    return reader.own_sent(msg) and any(name.lower() == g.RIG_HEADER.lower() and value.strip().lower() == g.RIG_NAME
                                        for name, value in g._mail_headers(msg))


def _idea_subject(reader: g.MailReader, msg: Mapping[str, Any], cfg: tuple[Path, str, str]) -> str | None:
    _, prefix, label = cfg
    pairs = g._mail_headers(msg)
    subject = g._decode_rfc2047(next((v for k, v in pairs if k.lower() == "subject"), ""))
    sent = reader.own_sent(msg)
    prefixed = sent and bool(prefix) and subject.casefold().startswith(prefix.casefold())
    recipients = email.utils.getaddresses([v for k, v in pairs if k.lower() in ("to", "cc", "bcc")])
    only_self = sent and bool(recipients) and all(reader.comms._addr_key(a) == reader.comms._addr_key(reader.acct["address"])
                                                for _, a in recipients)
    if not (prefixed or only_self or label and label in msg.get("labelIds", [])):
        return None
    return subject[len(prefix):].strip() if prefixed else subject


def _ideas_state(reader: g.MailReader) -> dict[str, Any]:
    doc = _json(reader, "ideas.json", {"v": 1, "filed": {}})
    if type(doc.get("v")) is not int or doc["v"] != 1 or set(doc) != {"v", "filed"} or not isinstance(doc["filed"], dict):
        raise g.Refused("ideas.json has an invalid shape")
    for mid, row in doc["filed"].items():
        g._mail_id(mid)
        if (not isinstance(row, dict) or set(row) != {"at", "received"}
                or any(type(row[k]) not in (int, float) or not math.isfinite(row[k]) or row[k] < 0 for k in row)):
            raise g.Refused("ideas.json has an invalid filing time")
    return doc


def _spool(reader: g.MailReader) -> list[dict[str, Any]]:
    path = _path(reader, "spool.jsonl")
    if not os.path.lexists(path):
        return []
    if _faults(reader, path):
        raise g.Refused("spool.jsonl custody failed")
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    except (ValueError, UnicodeError):
        raise g.Refused("spool.jsonl does not read") from None
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"chat", "message", "at", "sender", "domain", "listed"}
                or not isinstance(row["chat"], str) or not re.fullmatch(r"#[1-9][0-9]*", row["chat"])
                or type(row["at"]) is not int or row["at"] < 0 or type(row["listed"]) is not bool
                # Labels were scrubbed by the comms of the day they were written: check their shape
                # (one printable line, bounded), never equality with today's scrubber, whose rules move.
                or any(not isinstance(row[k], str) or len(row[k]) > 1000
                       or g._mail_text(row[k], reader.comms, scrub=False) != row[k]
                       for k in ("sender", "domain"))):
            raise g.Refused("spool.jsonl has an invalid shape")
        g._mail_id(row["message"])
    return rows


def _save_spool(reader: g.MailReader, rows: list[dict[str, Any]]) -> None:
    path = _path(reader, "spool.jsonl")
    if os.path.lexists(path) and _faults(reader, path):
        raise g.Refused("spool.jsonl custody failed")
    _atomic_bytes(path, "".join(json.dumps(row, ensure_ascii=True) + "\n" for row in rows).encode())


def _acknowledged(reader: g.MailReader) -> set[str]:
    doc = _json(reader, "spool-acks.json", {"v": 1, "history_id": "", "messages": []})
    if (set(doc) != {"v", "history_id", "messages"} or type(doc.get("v")) is not int or doc["v"] != 1
            or not isinstance(doc.get("history_id"), str)
            or not re.fullmatch(r"(?:[1-9][0-9]*)?", doc["history_id"])
            or not isinstance(doc.get("messages"), list)):
        raise g.Refused("spool-acks.json has an invalid shape")
    ids = {g._mail_id(mid) for mid in doc["messages"]}
    if len(ids) != len(doc["messages"]):
        raise g.Refused("spool-acks.json has duplicate message ids")
    cursor = _cursor(reader, "cursor.json")
    checkpoint = cursor["history_id"] if cursor else ""
    return ids if doc["history_id"] == checkpoint else set()


def _save_acknowledged(reader: g.MailReader, ids: set[str]) -> None:
    cursor = _cursor(reader, "cursor.json")
    _save(reader, "spool-acks.json", {"v": 1, "history_id": cursor["history_id"] if cursor else "",
                                       "messages": sorted(ids)})


def _prepare(reader: g.MailReader, changes: dict[str, tuple[str, bool]], cfg: tuple[Path, str, str] | None,
             filed: dict[str, Any]) -> tuple[list[Any], list[Any]]:
    messages, notes = [], []
    sent = reader.comms.sent_message_ids(reader.acct, book=reader.book, env=reader.env)
    threads = {}
    for mid, (tid, added) in changes.items():
        if tid not in threads:
            fetched = reader._fetch_thread(tid, missing_ok=True)
            threads[tid] = fetched[0] if fetched else None
        thread = threads[tid]
        if thread is None:
            continue
        msg = next((m for m in thread["messages"] if m["id"] == mid), None)
        if msg is None:
            continue  # deleted or still an unsent draft
        messages.append((tid, msg, added))
        if not cfg or mid in filed or mid in sent or rig_sent(reader, msg) or msg not in reader.readable_messages(thread):
            continue
        subject = _idea_subject(reader, msg, cfg)
        if subject is None:
            continue
        doc = reader.get("messages/" + mid, {"format": "full", "fields": "id,payload"})
        if doc.get("id") != mid or not isinstance(doc.get("payload"), dict):
            raise g.Refused("Gmail returned an invalid idea message")
        own = reader.own_sent(msg)
        body = g._mail_text(g._mail_body(doc["payload"]), reader.comms, multiline=True, scrub=not own)
        title = g._mail_text(subject, reader.comms, scrub=not own) or "Mail idea"
        text = f"# {title}\n\n{g.MAIL_DATA}\n\n" + "\n".join("> " + line for line in body.splitlines()) + "\n"
        notes.append((cfg[0] / ("gmail-rig-" + mid + ".md"), text, msg))
    _inbox_io([dict(path=str(p), text=t, write=False, mtime=0) for p, t, _ in notes])
    return messages, notes


def _draft_changes(reader: g.MailReader) -> list[tuple[int, str]]:
    changes = []
    for row in reader.comms.list_drafts(reader.acct, status="waiting", book=reader.book, env=reader.env):
        pid = g._draft_id(row.get("provider_id"))
        doc = reader.get("drafts/" + pid, {"format": "minimal", "fields": "id,message(id,threadId)"}, missing_ok=True)
        if doc is None:
            changes.append((row["n"], "sent" if g._draft_sent_in_thread(reader, row) else "discarded"))
        elif doc.get("id") != pid or not isinstance(doc.get("message"), dict):
            raise g.Refused("Gmail returned an invalid draft")
    return changes


def _backfill(reader: g.MailReader, cfg: tuple[Path, str, str] | None, limit: int) -> dict[str, tuple[str, bool]]:
    if not cfg:
        return {}
    sent = reader.comms.sent_message_ids(reader.acct, book=reader.book, env=reader.env)
    selected = {}
    cutoff = -1
    streams = [(reader._iter_thread_pages(page_size=min(100, limit), label_ids=(label,)), math.inf)
               for label in dict.fromkeys(("SENT", cfg[2]) if cfg[2] else ("SENT",))]
    # Give each stream a turn before advancing either again. A candidate in one
    # stream can stop the other even when that other stream has no ideas at all.
    while streams:
        remaining = []
        for stream, bound in streams:
            if bound <= cutoff:
                continue
            current = next(stream, None)
            if current is None:
                continue
            thread, raw_max = current
            for msg in reader.readable_messages(thread):
                if msg["id"] not in sent and not rig_sent(reader, msg) and _idea_subject(reader, msg, cfg) is not None:
                    selected[msg["id"]] = (thread["id"], msg)
            newest = sorted(selected.items(), key=lambda pair: g._mail_stamp(pair[1][1]), reverse=True)[:limit]
            selected = dict(newest)
            cutoff = g._mail_stamp(newest[-1][1][1]) if len(newest) == limit else -1
            # A thread can have recent unrelated mail beside an older idea.
            # Retain its raw upper bound, not its newest qualifying timestamp.
            remaining.append((stream, raw_max))
        streams = remaining
    return {mid: (tid, False) for mid, (tid, _) in selected.items()}


def _live(reader: g.MailReader, tid: str) -> list[dict[str, Any]]:
    """A thread's messages as they stand now, newest last, without Spam and Trash. Another scope's mail is among them:
    it may be the one that came last, and is for no caller to show."""
    fetched = reader._fetch_thread(tid, missing_ok=True, whole=True)
    return [m for m in fetched[0]["messages"] if not {"SPAM", "TRASH"} & set(m.get("labelIds") or [])] if fetched else []


def _reply_rows(reader: g.MailReader, tid: str) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
    """The message to answer and what of its thread both the caller may read and the one being answered was on, or None
    where nothing is to be answered: the owner wrote last, or the newest message is unreadable here, automatic or
    without one From."""
    messages = _live(reader, tid)
    newest = messages[-1] if messages else None
    if (newest is None or reader.foreign(newest) or "SENT" in (newest.get("labelIds") or [])
            or automatic_mail(reader, newest)):
        return None
    try:
        if _reserved(reader, tid):
            return None
    except g.Refused as exc:
        raise reader.comms.NoCall(str(exc)) from None  # a damaged record ends the replies, not the watch
    address = reader.comms.one_from(g._mail_headers(newest))
    readable = reader.readable_messages({"messages": [m for m in messages if not reader.foreign(m)]})
    if address is None or newest not in readable:
        return None
    rows = []
    for m in [m for m in readable if m is newest or reader.comms.on_message(g._mail_headers(m), address)][-REPLY_MESSAGES:]:
        try:
            doc = g._full_message(reader, m)  # a failed read ends the pass, its cursor kept
        except RecursionError:
            return None  # nested past this Python's JSON decoder, on every later pass too: never shown, so not answered
        if doc is None and m is newest:
            return None
        if doc is not None:
            try:
                role = ("owner" if "SENT" in (m.get("labelIds") or [])  # a send-as alias too
                        else "contact" if reader.sender(m)[0] else "unknown")
                # The book's name for a contact is the owner's own, and the text goes to that contact.
                sender = "self" if role == "owner" else reader.from_name(m)
                with reader.comms.mail_cpu(g.Refused("a message took too long to read")):
                    rows.append({**g._mail_row(reader, m, doc), "role": role, "sender": sender,
                                 "attached": g._unseen_parts(doc["payload"])})
            except g.Refused:
                return None  # a body that cannot be shown is never answered as if it were empty
    return newest, rows


def _renew(reader: g.MailReader) -> None:
    """The book as it stands now: a pass may last minutes, and the owner may have taken a permission back meanwhile."""
    try:
        caller, book, acct = g.resolve_account(reader.comms, reader.acct["id"], "read", reader.env)
    except g.Refused as exc:
        raise reader.comms.closed_account(exc) from None
    reader.comms.same_account(reader.acct, acct)
    reader.caller, reader.book, reader.acct = caller, book, acct


def _answer(reader: g.MailReader, threads: list[str]) -> Mapping[str, int]:
    """comms' reply calls over the pass's new mail. The caller holds the account's watch.lock."""
    comms = reader.comms
    if not threads or not reader.acct.get("playbook"):
        return {}
    if not hasattr(comms, "reply_calls") or not hasattr(comms, "sign") or not g._token_has_compose(reader.token):
        print("gmail-rig: no reply calls: comms here predates them, or the sign-in cannot draft", file=sys.stderr)
        return {}
    g._timeout_seconds(reader.env)
    g._send_wait_seconds(reader.env)
    chosen: dict[str, dict[str, Any]] = {}

    def read(tid: str) -> list[dict[str, Any]] | None:
        _renew(reader)
        found = _reply_rows(reader, tid)
        if found is None:
            return None
        chosen[tid] = found[0]
        return found[1]

    def send(tid: str, text: str) -> int:
        try:
            _renew(reader)
            if [m["id"] for m in _live(reader, tid)[-1:]] != [chosen[tid]["id"]]:
                raise g.Refused("a newer message came while the reply was written")
            if reader.foreign(chosen[tid]):
                raise g.Refused("the message is no longer readable")
            _reserve(reader, tid)
            return g._reply_selected(reader, tid, chosen[tid], text=text)
        except (g.Refused, comms.Refused, OSError) as exc:
            code = getattr(exc, "code", 2)
            print("gmail-rig: a reply %s: %s" % ("may have gone" if code == 3 else "was not made", refusal_text(exc, comms)),
                  file=sys.stderr)
            return code

    return comms.reply_calls(reader.book, reader.caller, reader.acct, threads, read=read, send=send, env=reader.env)


def _pass(reader: g.MailReader, *, dry_run: bool, resync: bool, backfill: int, ideas_only: bool) -> int:
    name = "ideas-cursor.json" if ideas_only else "cursor.json"
    cursor = _cursor(reader, name)
    if cursor and backfill and not resync:
        raise g.Refused("--backfill is for a first run or --resync only")
    cfg = _ideas_config(reader)
    if cursor and not resync:
        newest, changes = _history(reader, cursor, name, cfg[2] if cfg else "")  # every page before any write
    else:
        newest = reader.get("profile", {"fields": "historyId"}).get("historyId")
        if not isinstance(newest, str) or not re.fullmatch(r"[1-9][0-9]*", newest):
            raise g.Refused("Gmail returned an invalid profile history id")
        changes = {}
        if resync:
            start = dt.datetime.fromtimestamp(cursor["at"], dt.timezone.utc).isoformat() if cursor else "unknown"
            print(f"resync gap: {start} to {dt.datetime.now(dt.timezone.utc).isoformat()}; read that interval in the mailbox")
        if backfill:
            changes = _backfill(reader, cfg, backfill)
    ideas = _ideas_state(reader)
    acknowledged = set() if ideas_only else _acknowledged(reader)
    spool = [] if ideas_only else [row for row in _spool(reader) if row["message"] not in acknowledged]
    messages, notes = _prepare(reader, changes, cfg, ideas["filed"])
    drafts = [] if ideas_only else _draft_changes(reader)
    # SENT keeps mail sent from a send-as alias out: own_sent matches the account's own address only.
    inbound = [(tid, m) for tid, m, added in messages if added and not reader.own_sent(m)
               and not {"SPAM", "TRASH", "SENT"} & set(m.get("labelIds") or [])
               and reader.comms.one_from(g._mail_headers(m)) != reader.comms._addr_key(reader.acct["address"])]
    if dry_run:
        print(f"would file {len(notes)} ideas, spool {len(inbound)} new mail, reconcile {len(drafts)} drafts; cursor kept")
        return 0
    # Deterministic names recover a crash between note and ledger: a note already there is kept.
    _inbox_io([dict(path=str(p), text=t, write=True, mtime=g._mail_stamp(m) / 1000) for p, t, m in notes])
    for _, _, msg in notes:
        ideas["filed"][msg["id"]] = {"at": time.time(), "received": g._mail_stamp(msg) / 1000}
    ideas["filed"] = dict(sorted(ideas["filed"].items(), key=lambda pair: pair[1]["at"])[-5000:])
    if cfg:
        _save(reader, "ideas.json", ideas)
    if not ideas_only:
        refs = reader.refs([{"id": tid, "messages": [m]} for tid, m in inbound])
        known = {row["message"] for row in spool} | acknowledged
        for tid, msg in inbound:
            if msg["id"] not in known:
                listed, sender, domain = reader.sender(msg)
                spool.append(dict(chat=refs[tid], message=msg["id"], at=g._mail_stamp(msg),
                                  sender=g._mail_text(sender, reader.comms),
                                  domain=g._mail_text(domain, reader.comms), listed=listed))
                known.add(msg["id"])
        _save_spool(reader, spool)
        for n, status in drafts:
            reader.comms.update_draft_status(reader.acct, n, status, book=reader.book, env=reader.env)
        reader.comms.refresh_card(reader.acct, book=reader.book, env=reader.env)
    floor = ((cursor["at"] if cursor else time.time()) - LATE) * 1000
    replies = {} if ideas_only else _answer(reader, [tid for tid, m in inbound if g._mail_stamp(m) >= floor])
    waiting = len(reader.comms.list_drafts(reader.acct, status="waiting", book=reader.book, env=reader.env))
    _save(reader, name, {"v": 1, "host": g._host_name(reader.comms.common), "history_id": newest, "at": time.time()})
    print(f"{len(notes)} ideas filed, {len(inbound)} new mail, {replies.get('drafted', 0)} drafts made, "
          f"{sum(s == 'sent' for _, s in drafts) + replies.get('sent', 0)} sent, {waiting} waiting")
    return 0


def cmd_watch(comms: ModuleType, account_id: str, *, dry_run: bool = False, resync: bool = False,
              backfill: int = 0, ideas_only: bool = False, env: Mapping[str, str] | None = None) -> int:
    if not 0 <= backfill <= 5000:
        raise g.Refused("backfill must be between 0 and 5000")
    reader = _reader(comms, account_id, dry_run=dry_run, verb="ideas" if ideas_only else "watch", env=env)
    try:
        with _lock(reader, dry_run):
            if not dry_run:
                reader.token = g.ensure_token(comms, reader.caller, reader.acct, require_compose=False, env=env)
            return _pass(reader, dry_run=dry_run, resync=resync, backfill=backfill, ideas_only=ideas_only)
    except LockBusy as e:
        # A send or chats --new overlapping the timer is no failed pass: the next tick runs it.
        if os.environ.get("GMAIL_RIG_SCHEDULED") != "1":
            raise
        print(f"gmail-rig: {e}; this scheduled pass is skipped", file=sys.stderr)
        return 0


def cmd_report(comms: ModuleType, account_id: str) -> int:
    caller, book, acct = g.resolve_account(comms, account_id, "read")
    if str(comms.decide(book, caller, "ideas", acct["id"])) != "files ideas":
        raise g.Refused("this account files no ideas")
    reader = object.__new__(g.MailReader)
    reader.comms, reader.acct = comms, acct
    reader.paths = g.custody_paths(comms, caller, acct)
    rows = [r for r in _ideas_state(reader)["filed"].values() if r["at"] >= time.time() - 7 * 86400]
    lags = sorted(max(0, (r["at"] - r["received"]) / 60) for r in rows)
    print(f"7d ({len(lags)} filed): p90 {lags[math.ceil(len(lags) * .9) - 1]:.1f} min (target <= 20 min)" if lags
          else "7d (0 filed): no ideas filed")
    return 0


def cmd_new(comms: ModuleType, account_id: str, *, limit: int = 20, unlisted: bool = False, json_out: bool = False) -> int:
    if not 1 <= limit <= 500:
        raise g.Refused("limit must be between 1 and 500")
    reader = g.MailReader(comms, account_id, require_compose=False)
    # A read-only caller can list live mail but cannot consume another scope's spool.
    if not comms.own(reader.caller, reader.acct) or reader.caller.kind == "mixed" or (
            reader.caller.confidential and not comms.is_conf(reader.acct)):
        raise g.Refused("the spool belongs to the account's own scope")
    watch_host = str(reader.acct.get("watch") or "").strip().lower()
    if watch_host != g._host_name(comms.common):
        # The spool lives on the watch host alone: an empty list here would read as "no new mail".
        raise g.Refused(f"the spool lives on the account's watch host ({watch_host or 'none set'}); run chats --new there")
    with _lock(reader):
        spool, out, kept = _spool(reader), [], []
        threads = {}
        acknowledged = _acknowledged(reader)
        for row in sorted(spool, key=lambda r: r["at"], reverse=True):
            if row["message"] in acknowledged:
                continue
            if len(out) >= limit:
                kept.append(row)
                continue
            tid = reader.refs([], row["chat"])
            if tid not in threads:
                fetched = reader._fetch_thread(tid, missing_ok=True)
                threads[tid] = {m["id"]: m for m in fetched[0]["messages"]} if fetched else {}
            msg = threads[tid].get(row["message"])
            if msg is None:
                acknowledged.add(row["message"])
                continue
            listed, sender, domain = reader.sender(msg)  # current book; stale spool grants nothing
            if unlisted and listed:
                kept.append(row)
            else:
                out.append(dict(chat=row["chat"], at=row["at"], sender=sender, domain=domain, listed=listed))
                acknowledged.add(row["message"])
        g._emit_mail(out, json_out)
        # Keep receipts even if the pending-row rewrite fails. Their checkpoint expires
        # only when watch commits its newer cursor, while this same lock excludes readers.
        _save_acknowledged(reader, acknowledged)
        _save_spool(reader, kept)
    return 0


def _run(argv: list[str], *, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        raise g.Refused("job helper unavailable or timed out") from None


def _launcher(common: ModuleType) -> str:
    override = os.environ.get("GMAIL_RIG_LAUNCHCTL")
    if override:
        return override
    if platform.system() == "Darwin":
        return "launchctl"
    tool = common.tool("systemd-launchctl")
    if not tool or not os.access(tool, os.X_OK):
        raise g.Refused("systemd-launchctl is required on a Linux node")
    return str(tool)


def _checkout_git_dir() -> Path | None:
    """The common .git of the checkout this copy sits in, or None for a plugin install."""
    here = Path(__file__).resolve().parent.parent / "bin/gmail-rig"
    result = g._run_git(here.parents[3], "rev-parse", "--path-format=absolute", "--git-common-dir")
    common = Path(result.stdout.decode().strip()) if result is not None and not result.returncode else None
    return common if common is not None and common.name == ".git" else None


def _main_tool() -> Path:
    common = _checkout_git_dir()
    # Outside a checkout (a plugin install) the job runs this copy, as discord-rig's and whatsapp-rig's do.
    if common is None:
        return Path(__file__).resolve().parent.parent / "bin/gmail-rig"
    return common.parent / "modules/gmail-rig/bin/gmail-rig"


def _same_tool(main: Path) -> bool:
    here = Path(__file__).resolve().parent.parent
    return all((main.parent.parent / rel).is_file() and (here / rel).read_bytes() == (main.parent.parent / rel).read_bytes()
               for rel in ("bin/gmail-rig", "lib/find_core.py", "lib/gmaillib.py", "lib/gmailwatch.py"))


def _job_folder(comms: ModuleType, caller: Any, book: dict[str, Any], acct: dict[str, Any]) -> Path:
    home, _, _, projects = comms.comms_state.resolve_roots(book=book)
    if "public" in acct["scopes"]:
        return home
    scope = acct.get("_file") or next(iter(acct["scopes"]), "")
    folder = comms.anchor_checkout(scope, caller.reg, projects_dir=projects,
                                    config_dir=comms.config_root())
    if folder is None:
        raise g.Refused("the account's job checkout is missing")
    return folder


def _job_env(comms: ModuleType) -> dict[str, str]:
    env = {"HOME": str(Path.home()), "PATH": os.environ.get("GMAIL_RIG_JOB_PATH") or
           "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
           "REGATTA_CONFIG": str(comms.config_root()), "REGATTA_STATE": str(comms.state_root()),
           "CLAUDE_UNATTENDED": "1", "REGATTA_UNATTENDED": "1", "GMAIL_RIG_SCHEDULED": "1"}
    if _checkout_git_dir() is None:
        # A plugin install's job has no checkout beside it: it finds the core and comms the way its
        # installer did, through the installer's own login dir (installed_plugins.json, which follows
        # plugin updates) and REGATTA_HOME. Never a pin to the core's cache folder, which an update
        # leaves behind. _loads_comms proves the result at install time.
        for name in ("CLAUDE_CONFIG_DIR", "REGATTA_HOME"):
            if os.environ.get(name):
                env[name] = os.environ[name]
    return env


_LOADS_COMMS = "import sys; sys.path.insert(0, sys.argv[1]); import gmaillib; sys.exit(0 if gmaillib.load_comms()[0] else 1)"  # cq: path-load a child probe loads gmail-rig's own lib


def _loads_comms(env: Mapping[str, str], cwd: str, lib: Path | None = None, timeout: float = 30.0) -> bool:
    """Whether the job's own environment finds the core and comms: the installer's process already
    has both imported, so only a child under the job's environment and folder can tell."""
    try:
        return subprocess.run([sys.executable, "-I", "-c", _LOADS_COMMS, str(lib or Path(__file__).resolve().parent)],
                              env=dict(env), cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=timeout).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _job_definition(comms: ModuleType, caller: Any, book: dict[str, Any], acct: dict[str, Any],
                    paths: dict[str, Any], installed: dict[str, Any] | None = None) -> dict[str, Any]:
    dom = comms.common.launchd_domain()
    log = str(paths["token_path"].parent / "watch.log")
    env = _job_env(comms)
    saved = (installed or {}).get("EnvironmentVariables")
    if not os.environ.get("GMAIL_RIG_JOB_PATH") and isinstance(saved, dict):
        saved_path = saved.get("PATH")
        if isinstance(saved_path, str) and saved_path.strip():
            env["PATH"] = saved_path
    # Keep the job's interpreter while it still runs: a check from another python3 on PATH
    # is no drift. A vanished interpreter falls back to this one, so check reports it owed.
    python = sys.executable
    saved_args = (installed or {}).get("ProgramArguments")
    if isinstance(saved_args, list) and saved_args and isinstance(saved_args[0], str):
        saved_python = saved_args[0]
        if os.path.isabs(saved_python) and os.path.isfile(saved_python) and os.access(saved_python, os.X_OK):
            python = saved_python
    return {"Label": "dev.regatta.gmail-rig.watch." + paths["key"],
            "ProgramArguments": [python, str(_main_tool()), "watch", "--account", acct["id"]],
            "StartInterval": 900, "WorkingDirectory": str(_job_folder(comms, caller, book, acct)),
            "EnvironmentVariables": env, "StandardOutPath": log, "StandardErrorPath": log,
            **comms.common.launchd_session_keys(dom)}


def _logbook(common: ModuleType, env: Mapping[str, str], *, probe: bool = False) -> tuple[str, str]:
    lines, why = common.config_read("helm/logbook-repo")
    if why:
        raise g.Refused("helm/logbook-repo could not be read")
    if not lines or len(lines) != 1 or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", lines[0]):
        raise g.Refused("helm/logbook-repo is required for job failures")
    repo = lines[0]
    gh = shutil.which("gh", path=env["PATH"])
    if not gh:
        raise g.Refused("gh is missing from the job PATH")
    if probe:
        for args, expected in ((["auth", "status"], None), (["api", "repos/" + repo, "--jq", ".has_issues"], "true"),
                               (["api", "repos/" + repo, "--jq", ".permissions.push"], "true"),
                               (["api", "repos/" + repo + "/labels/bug", "--jq", ".name"], "bug")):
            result = _run([gh, *args], env=env)
            if result.returncode or expected is not None and result.stdout.strip() != expected:
                raise g.Refused("job logbook auth, repository or bug label check failed")
        _report_head(gh, repo, env)
    return gh, repo


def _report_head(gh: str, repo: str, env: Mapping[str, str]) -> str:
    result = _run([gh, "api", "repos/" + repo + "/commits/HEAD", "--jq", ".sha"], env=env)
    sha = result.stdout.strip()
    if result.returncode or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise g.Refused("job logbook needs an initial commit for its reporting lock")
    return sha


@dataclass
class _ReportAttempt:
    ambiguous: bool = False


@contextmanager
def _report_lock(gh: str, repo: str, env: Mapping[str, str]) -> Iterator[_ReportAttempt]:
    # GitHub creates a ref atomically across all hosts. Never steal or expire it:
    # after a crash or an ambiguous response an owner must repair the held ref.
    ref = "regatta/locks/gmail-rig-report"
    sha = _report_head(gh, repo, env)
    result = _run([gh, "api", "repos/" + repo + "/git/refs", "--method", "POST",
                   "-f", "ref=refs/" + ref, "-f", "sha=" + sha], env=env)
    if result.returncode:
        raise g.Refused("job logbook reporting lock held or unavailable")
    attempt = _ReportAttempt()
    try:
        yield attempt
    finally:
        if not attempt.ambiguous and _run([gh, "api", "repos/" + repo + "/git/refs/" + ref, "--method", "DELETE"], env=env).returncode:
            raise g.Refused("job logbook reporting lock could not be released")


def report_failure(comms: ModuleType, code: int) -> None:
    """Called only for a failed standing job; no account or mail enters the issue."""
    try:
        env = _job_env(comms)
        env["PATH"] = os.environ.get("PATH", env["PATH"])
        gh, repo = _logbook(comms.common, env)
        with _report_lock(gh, repo, env) as attempt:
            title = "gmail-rig watch failed"
            # Enumerate the REST collection: search indexing can lag a create
            # even while reporters hold a cross-host lock in sequence.
            result = _run([gh, "api", "repos/" + repo + "/issues?state=open&labels=bug&per_page=100",
                           "--paginate", "--jq", ".[].title"], env=env)
            if result.returncode:
                raise g.Refused("job logbook lookup failed")
            if title in result.stdout.splitlines():
                return
            host = g.scrub_text(g._host_name(comms.common), comms)
            body = (f"Gmail's scheduled watch failed on {host} (exit {code}). Run gmail-rig check there; "
                    "a job whose account has left the book is removed with gmail-rig install --unschedule --account ID.")
            # A timeout or nonzero exit cannot prove GitHub rejected the create.
            # Keep the ref held until an owner reconciles its remote outcome.
            attempt.ambiguous = True
            if _run([gh, "issue", "create", "--repo", repo, "--title", title, "--label", "bug", "--body", body], env=env).returncode:
                raise g.Refused("job logbook create failed")
            attempt.ambiguous = False
    except (g.Refused, ValueError, OSError):
        print("gmail-rig: could not report the failed watch to the logbook", file=sys.stderr)


def _plist(path: Path) -> dict[str, Any] | None:
    if not os.path.lexists(path):
        return None
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077:
        raise g.Refused("watch plist custody failed")
    try:
        data = plistlib.loads(path.read_bytes())
    # plistlib's whole family: a torn or deep file, a <date> without its Z (AttributeError), a <key> outside a dict (IndexError).
    except (ValueError, plistlib.InvalidFileException, ExpatError, RecursionError, AttributeError, IndexError):
        raise g.Refused("watch plist does not read") from None
    if not isinstance(data, dict):
        raise g.Refused("watch plist has an invalid shape")
    return data


def _polling_ready(state: subprocess.CompletedProcess[str]) -> bool:
    return state.returncode == 0 and (platform.system() == "Darwin" or bool(
        re.search(r"^\s*timer = active\s*$", state.stdout, flags=re.MULTILINE)))


def _wait_unloaded(lc: str, target: str) -> None:
    deadline = time.monotonic() + 30
    for attempt in range(30):
        if time.monotonic() >= deadline:
            break
        if _run([lc, "print", target]).returncode:
            return
        if attempt < 29:
            time.sleep(1)
    raise g.Refused("watch job did not unload before the wait limit")


def _bootstrap_job(lc: str, target: str, path: Path) -> None:
    for attempt in range(2):
        result = _run([lc, "bootstrap", target.rsplit("/", 1)[0], str(path)])
        if result.returncode == 0:
            if _polling_ready(_run([lc, "print", target])):
                return
            raise g.Refused("watch job readiness could not be verified")
        if attempt == 0:
            time.sleep(1)
    raise g.Refused("watch job bootstrap failed")


def _restore_job(lc: str, target: str, path: Path, before: bytes | None, loaded: bool) -> None:
    # A timed-out launcher may already have loaded or unloaded a job. Clear any
    # partial replacement; an absent job may make bootout fail, so verify the result.
    try:
        _run([lc, "bootout", target])
    except g.Refused:
        pass
    _wait_unloaded(lc, target)
    if before is None:
        path.unlink(missing_ok=True)
    elif not path.exists() or path.read_bytes() != before:
        _atomic_bytes(path, before)
    if loaded:
        if before is None:
            raise g.Refused("previous watch job could not be reloaded")
        _bootstrap_job(lc, target, path)
    state = _run([lc, "print", target])
    if loaded and not _polling_ready(state) or not loaded and state.returncode == 0:
        raise g.Refused("previous watch job state could not be verified")
    if before is None and path.exists() or before is not None and path.read_bytes() != before:
        raise g.Refused("previous watch plist could not be verified")


def _locked_install(reader: g.MailReader, lc: str, dom: str, path: Path, wanted: dict[str, Any]) -> int:
    target = dom + "/" + wanted["Label"]
    with _lock(reader):
        # Preflight can outlast a timer tick. Inspect again while excluding any pass
        # that could write account state before stopping or replacing its job.
        state, current = _run([lc, "print", target]), _plist(path)
        loaded = state.returncode == 0
        if _polling_ready(state) and current == wanted:
            print("ok    identical loaded watch job kept")
            return 0
        if loaded and re.search(r"\bpid = [1-9][0-9]*|state = running", state.stdout):
            raise g.Refused("watch job is running; update it after the pass ends")
        log = Path(wanted["StandardOutPath"])
        g._ensure_dir_0700(log.parent, stop_at=reader.paths["stop_st"])
        if os.path.lexists(log):
            if _faults(reader, log):
                raise g.Refused("watch.log custody failed")
        else:
            fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.parent.is_symlink():
            raise g.Refused("LaunchAgents must be a real directory")
        before = path.read_bytes() if current is not None else None
        replacement = plistlib.dumps(wanted)
        try:
            if loaded and _run([lc, "bootout", target]).returncode:
                raise g.Refused("watch job bootout failed")
            _wait_unloaded(lc, target)
            _atomic_bytes(path, replacement)
            _bootstrap_job(lc, target, path)
        except (g.Refused, OSError) as exc:
            try:
                _restore_job(lc, target, path, before, loaded)
            except (g.Refused, OSError) as rollback:
                raise g.Refused("watch job replacement failed; rollback could not be verified; "
                                "run install --schedule --check") from rollback
            restored = "previous job restored" if loaded else "previous unloaded state restored"
            raise g.Refused("watch job replacement failed; " + restored) from exc
        print("ok    watch job installed, every 15 minutes")
        return 0


_STALE_LABEL = re.compile(r"dev\.regatta\.gmail-rig\.watch\.[A-Za-z0-9_-]+")


def _unschedule_stale(comms: ModuleType, account_id: str, refusal: g.Refused) -> int:
    """Remove the one job left behind by an account that has left the book (D1-B of the S15 landing).

    The job's label is keyed by the account's custody key, which needs the account, so a removed
    account's job is found by what its plist runs: `watch --account ID` as the last three words.
    Exactly one match is booted out and its plist removed; none or several refuse and touch nothing.
    An id any book entry still holds, visible or not, keeps the original refusal, so a hidden
    confidential account reads exactly as an absent one and its job is never this caller's to remove.
    """
    caller = comms.caller_scope()
    if not caller.attended or os.environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
        raise g.Refused("an unattended caller cannot change the watch job")
    wanted = comms.comms_state.name_key(account_id)
    if not account_id or not wanted:
        raise refusal
    if caller.kind == "torn":
        raise refusal
    book = comms.load_book(reg=caller.reg, torn_reg=False)
    if book.get("torn_registry") or book.get("shared_error") or book.get("scope_errors"):
        raise refusal
    # `accounts` drops closed entries (twins, invalid ones); `labels` keeps every entry's raw id, so a
    # closed confidential account still reads as held and its job is never this caller's to remove.
    if any(isinstance(a, dict) and comms.comms_state.name_key(a.get("id")) == wanted for a in book.get("accounts", [])):
        raise refusal
    if any(len(row) == 3 and row[1] == "accounts" and comms.comms_state.name_key(row[2]) == wanted
           for row in book.get("labels", ()) if isinstance(row, (list, tuple))):
        raise refusal
    agents = Path.home() / "Library/LaunchAgents"
    if agents.is_symlink():
        raise g.Refused("LaunchAgents must be a real directory")
    matches = []
    for path in sorted(agents.glob("dev.regatta.gmail-rig.watch.*.plist")) if agents.is_dir() else []:
        label = path.name[:-len(".plist")]
        if not _STALE_LABEL.fullmatch(label):
            continue
        doc = _plist(path)
        args = (doc or {}).get("ProgramArguments")
        if (isinstance(doc, dict) and doc.get("Label") == label and isinstance(args, list) and len(args) >= 3
                and all(isinstance(a, str) for a in args) and args[-3:-1] == ["watch", "--account"]
                and comms.comms_state.name_key(args[-1]) == wanted):
            matches.append((path, label))
    if not matches:
        raise refusal
    if len(matches) > 1:
        raise g.Refused(f"{len(matches)} watch jobs name this account; remove them by hand")
    path, label = matches[0]
    lc, dom = _launcher(comms.common), comms.common.launchd_domain()
    target = dom + "/" + label
    if platform.system() != "Darwin" and _run([lc, "manager"]).returncode:
        raise g.Refused("systemd-launchctl: no user manager")
    guard = comms.common.tool("jobguard.py")
    if not guard:
        raise g.Refused("wharf-runs jobguard.py is required")
    if _run([sys.executable, str(guard), "check", lc, str(path), "--timed"]).returncode:
        raise g.Refused("jobguard refused the watch job's location")
    if _run([lc, "print", target]).returncode == 0:
        if _run([lc, "bootout", target]).returncode:
            raise g.Refused("watch job bootout failed")
        # A successful bootout may leave the job registered: remove the plist only once it is gone.
        _wait_unloaded(lc, target)
    path.unlink()
    print("ok    watch job of an account no longer in the book removed")
    return 0


def _install(comms: ModuleType, account_id: str, *, check: bool, dry_run: bool, unschedule: bool) -> int:
    if not check and not dry_run and (comms.common.unattended_caller() or os.environ.get("GMAIL_RIG_SCHEDULED")):
        raise g.Refused("an unattended caller cannot change the watch job")
    try:
        caller, book, acct = g.resolve_account(comms, account_id, "read")
    except g.Refused as exc:
        if unschedule and not check and not dry_run and str(exc) == "no such account":
            return _unschedule_stale(comms, account_id, exc)
        raise
    if not check and not dry_run and (not caller.attended or os.environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")):
        raise g.Refused("an unattended caller cannot change the watch job")
    paths = g.custody_paths(comms, caller, acct)
    key = paths["key"]
    label = "dev.regatta.gmail-rig.watch." + key
    path = Path.home() / "Library/LaunchAgents" / (label + ".plist")
    lc, dom = _launcher(comms.common), comms.common.launchd_domain()
    target = dom + "/" + label
    if platform.system() != "Darwin" and _run([lc, "manager"]).returncode:
        raise g.Refused("systemd-launchctl: no user manager")
    state = _run([lc, "print", target])
    loaded, current = state.returncode == 0, _plist(path)
    guard = comms.common.tool("jobguard.py")
    if not guard:
        raise g.Refused("wharf-runs jobguard.py is required")
    if not check and not dry_run and _run([sys.executable, str(guard), "check", lc, str(path), "--timed"]).returncode:
        raise g.Refused("jobguard refused the watch job's location")
    if unschedule:
        if loaded:
            if _run([lc, "bootout", target]).returncode:
                raise g.Refused("watch job bootout failed")
            _wait_unloaded(lc, target)  # a successful bootout may leave the job registered
        if current is not None:
            path.unlink()
        print("ok    watch job removed")
        return 0
    wanted = _job_definition(comms, caller, book, acct, paths, installed=current)
    folder, env, main = Path(wanted["WorkingDirectory"]), wanted["EnvironmentVariables"], Path(wanted["ProgramArguments"][1])
    # The real folder and clean job environment decide scope; no scope flag is invented.
    cwd = os.getcwd()
    try:
        os.chdir(folder)
        cmd_watch(comms, acct["id"], dry_run=True, env=env)
    finally:
        os.chdir(cwd)
    _logbook(comms.common, env, probe=True)
    loads = _loads_comms(env, str(folder))
    state, current = _run([lc, "print", target]), _plist(path)
    ready = _polling_ready(state)
    same = _same_tool(main)
    if check:
        print("ok    watch dry run and logbook")
        print("ok    job environment loads comms" if loads else "owed  job environment cannot load the core or comms")
        print("ok    main checkout tool" if same else "owed  main checkout tool differs")
        print("ok    watch job loaded" if ready and current == wanted else "owed  watch job missing, inactive or differs")
        return 0 if loads and same and ready and current == wanted else 1
    if dry_run:
        print("would install the watch job every 15 minutes" + ("; main checkout differs" if not same else "")
              + ("" if loads else "; its environment cannot load the core or comms"))
        return 0
    if not loads:
        raise g.Refused("the job's environment cannot load the core or comms")
    if not same:
        raise g.Refused("the main checkout's gmail-rig differs; land this branch before installing")
    if ready and current == wanted:
        print("ok    identical loaded watch job kept")
        return 0
    reader = object.__new__(g.MailReader)
    reader.comms, reader.paths = comms, paths
    return _locked_install(reader, lc, dom, path, wanted)


def cmd_install(comms: ModuleType, account_id: str, *, check: bool = False, dry_run: bool = False, unschedule: bool = False) -> int:
    try:
        return _install(comms, account_id, check=check, dry_run=dry_run, unschedule=unschedule)
    except (g.Refused, comms.Refused, OSError) as exc:
        print("FAIL  schedule: " + refusal_text(exc, comms))
        return 1


def check_state(comms: ModuleType, caller: Any, book: dict[str, Any], acct: dict[str, Any],
                env: Mapping[str, str] | None = None) -> tuple[bool, list[str]]:
    """Check saved job state without changing it; global custody/placement stays in gmaillib."""
    if comms.is_conf(acct) and not comms.on_berth(acct, caller.reg):
        return True, []
    try:
        reader = object.__new__(g.MailReader)
        reader.comms, reader.acct = comms, acct
        reader.paths = g.custody_paths(comms, caller, acct, env=env)
        lines = []
        for name in ("cursor.json", "ideas-cursor.json"):
            cursor = _cursor(reader, name)
            if cursor:
                age = max(0, (time.time() - cursor["at"]) / 3600)
                lines.append(f"ok    {name}: {age:.1f} hours old")
        _ideas_state(reader)
        _spool(reader)
        _acknowledged(reader)
        _reservations(reader)
        watch_host = acct.get("watch", "")
        if not isinstance(watch_host, str):
            raise g.Refused("watch host must be text")
        if watch_host.strip().lower() != g._host_name(comms.common):
            return True, lines
        cfg = acct.get("ideas")
        if cfg:
            inbox = cfg.get("inbox")
            if not _inbox_answers(inbox):
                raise g.Refused("ideas.inbox must be an existing absolute directory, not a link, that answers")
        label = "dev.regatta.gmail-rig.watch." + reader.paths["key"]
        home = Path((os.environ if env is None else env).get("HOME") or str(Path.home()))
        doc = _plist(home / "Library/LaunchAgents" / (label + ".plist"))
        lc = _launcher(comms.common)
        dom = comms.common.launchd_domain()
        if (doc != _job_definition(comms, caller, book, acct, reader.paths, installed=doc)
                or not _polling_ready(_run([lc, "print", dom + "/" + label]))):
            return False, lines + ["owed  watch job missing, inactive or differs; install --schedule --check"]
        return True, lines + ["ok    watch job loaded"]
    except (g.Refused, comms.Refused, OSError) as exc:
        return False, ["FAIL  watch state: " + refusal_text(exc, comms)]
