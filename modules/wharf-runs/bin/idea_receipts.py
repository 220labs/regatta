#!/usr/bin/env python3
"""idea_receipts.py: the rules of an idea's admission receipt (S6 of docs/idea-start-2026-12-22.md).

No git and no subprocess. dispatch-queue calls admit_put for each first-admission CAS retry, then commits the receipt
and job together (S33). S7 closes unused attempts and keeps terminal proof; recovery copying remains S34.

An idea's topic is `bl-idea-v1-<12 hex note key>-<8 to 12 hex nonce>`, one per attempt. `bl-idea-v<number>`, alone or
followed by `-`, is reserved: a topic of another version or shape there is refused, never read as an ordinary one.

The file, at the root of a store's queue ref:
    {"version": 1, "receipts": {<destination, the repo word>: {<attempt, the topic>: <row, see row_ok>}}}
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import hmac
import json
import os
import re
from pathlib import Path
from typing import Any, Optional

VERSION = 1
RESERVED_RE = re.compile(r"bl-idea-v[0-9]+(?:-|$)")
TOPIC_RE = re.compile(r"bl-idea-v1-([0-9a-f]{12})-([0-9a-f]{8,12})")
KEY_RE = re.compile(r"note-[0-9a-f]{12}")
SHA_RE = re.compile(r"[0-9a-f]{40}")
GRANT_ID_RE = re.compile(r"[0-9a-f]{32}")
HEX64_RE = re.compile(r"[0-9a-f]{64}")   # a grant's signature, and the key as its file holds it
SIGNED = ("version", "grant_id", "idea_key", "destination", "attempt", "branch", "seed_tip", "issued_at", "expires_at")
KEY_FILE = Path("state") / "wharf-runs" / "idea-grant-key"   # under the config dir


def _match(rx: re.Pattern[str], v: Any) -> bool:
    return isinstance(v, str) and rx.fullmatch(v) is not None


def _whole(v: Any) -> bool:
    return type(v) is int and v > 0


def _text(v: Any, cap: int = 400) -> bool:
    return isinstance(v, str) and 0 < len(v) <= cap and v.isprintable()


def _version(v: Any) -> bool:
    return type(v) is int and v == VERSION


# ---- the topic

def reserved(topic: Any) -> bool:
    return isinstance(topic, str) and RESERVED_RE.match(topic) is not None


def idea_key(topic: Any) -> str:
    """The idea's key in an attempt's TOPIC; ValueError for any other topic, a reserved one of another shape included."""
    m = TOPIC_RE.fullmatch(topic) if isinstance(topic, str) else None
    if not m:
        raise ValueError("%r is no idea topic (bl-idea-v1-<12 hex>-<8 to 12 hex>)" % (str(topic)[:60],))
    return "note-" + m.group(1)


def make_topic(key: str, nonce: str = "") -> str:
    """A new attempt's topic for the idea KEY (`note-<12 hex>`)."""
    topic = "bl-idea-v1-%s-%s" % (str(key)[len("note-"):], nonce or os.urandom(6).hex())
    if not _match(KEY_RE, key) or not _match(TOPIC_RE, topic):
        raise ValueError("no idea topic from key %r and nonce %r" % (key, nonce))
    return topic


# ---- the receipts

def row_ok(row: Any, destination: str, attempt: str) -> bool:
    """Whether ROW is a receipt of ATTEMPT for DESTINATION, in one of its three states. `admitted`: the one job that may
    run it. `terminal`: that job ended, with its proof. `sealed`: it never ran and never will."""
    try:
        key = idea_key(attempt)
    except ValueError:
        return False
    if not isinstance(row, dict) or not _version(row.get("version")) \
            or [row.get(f) for f in ("destination", "attempt", "idea_key")] != [destination, attempt, key]:
        return False
    if row.get("state") == "sealed":
        return (row.get("job_id") is None and _whole(row.get("sealed_at")) and _text(row.get("sealed_by"))
                and _text(row.get("why")) and (row.get("branch") is None or _text(row["branch"]))
                and (row.get("seed_tip") is None or _match(SHA_RE, row["seed_tip"])))
    return (row.get("state") in ("admitted", "terminal")
            and all(_text(row.get(f)) for f in ("branch", "job_id", "entry_id", "admitted_by"))
            and _match(SHA_RE, row.get("seed_tip")) and _whole(row.get("admitted_at"))
            and (row.get("authority") == "grant" and _match(GRANT_ID_RE, row.get("grant_id"))
                 or row.get("authority") == "manual" and row.get("grant_id") is None)
            and (row["state"] == "admitted" or terminal_ok(row.get("terminal"), row)))


def terminal_ok(end: Any, row: dict[str, Any]) -> bool:
    """A queue's durable end, bound to the admitted job, never a parked run's outcome or an absent listing."""
    return (isinstance(end, dict) and _whole(end.get("at")) and _text(end.get("by"))
            and end.get("job_id") == row.get("job_id") and _text(end.get("entry_id"))
            and isinstance(end.get("proof"), dict)
            and end["proof"].get("road") in ("landed", "cancelled", "superseded"))


def seal(doc: dict[str, Any], destination: str, attempt: str, at: int, host: str, why: str,
         *, branch: Optional[str] = None, seed_tip: Optional[str] = None) -> dict[str, Any]:
    """The close's winner. Any admission or earlier seal stands; a seal grants no cancellation authority."""
    held = [rows[attempt] for rows in doc["receipts"].values() if attempt in rows]
    if held:
        if len(held) != 1 or held[0]["destination"] != destination:
            raise ValueError("the attempt belongs to another destination")
        return copy.deepcopy(held[0])
    row = dict(version=VERSION, destination=destination, attempt=attempt, idea_key=idea_key(attempt), state="sealed",
               job_id=None, sealed_at=at, sealed_by=host, why=why)
    row.update({k: v for k, v in (("branch", branch), ("seed_tip", seed_tip)) if v is not None})
    if not _text(destination) or not row_ok(row, destination, attempt):
        raise ValueError("the close's facts make no seal")
    return row


def parse(body: bytes) -> dict[str, Any]:
    """The receipts file's document; no bytes are no receipts. ValueError where anything in it does not read."""
    if not body:
        return {"version": VERSION, "receipts": {}}
    try:
        doc = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError) as x:
        raise ValueError("no JSON (%s)" % type(x).__name__) from x
    if not isinstance(doc, dict) or not _version(doc.get("version")) or not isinstance(doc.get("receipts"), dict):
        raise ValueError("no receipts document of version %d" % VERSION)
    for dest, rows in doc["receipts"].items():
        if not _text(dest) or not isinstance(rows, dict):
            raise ValueError("a destination does not read")
        for attempt, row in rows.items():
            if not row_ok(row, dest, attempt):
                raise ValueError("the receipt %r does not read" % attempt[:60])
    return doc


# ---- the starter's grant

def grant_key(config_dir: Path, create: bool = False) -> bytes:
    """This host's key for its starter's grants, made on CREATE where there is none. ValueError where it does not read."""
    p = Path(config_dir) / KEY_FILE
    try:
        if create and not os.path.lexists(p):
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name("%s.%d.%s.tmp" % (p.name, os.getpid(), os.urandom(4).hex()))
            try:
                with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                    f.write(os.urandom(32).hex() + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                with contextlib.suppress(FileExistsError):   # another process made the key first: that one stands
                    os.link(tmp, p)
            finally:
                tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
            raw = f.read(128).decode("ascii", "replace").strip()
    except OSError as x:
        raise ValueError("the grant key does not read (%s)" % (x.strerror or type(x).__name__)) from x
    if not _match(HEX64_RE, raw):
        raise ValueError("the grant key is malformed")
    return bytes.fromhex(raw)


def _sign(key: bytes, grant: dict[str, Any]) -> str:
    body = json.dumps([grant[f] for f in SIGNED], separators=(",", ":")).encode("ascii")
    return hmac.new(key, b"regatta-idea-grant-v1\0" + body, hashlib.sha256).hexdigest()


def issue_grant(config_dir: Path, *, destination: str, attempt: str, branch: str, seed_tip: str, issued_at: int,
                expires_at: int) -> dict[str, Any]:
    """The starter's word that ATTEMPT may start once: BRANCH at SEED_TIP, for DESTINATION, before EXPIRES_AT."""
    grant = {"version": VERSION, "grant_id": os.urandom(16).hex(), "idea_key": idea_key(attempt),
             "destination": destination, "attempt": attempt, "branch": branch, "seed_tip": seed_tip,
             "issued_at": issued_at, "expires_at": expires_at}
    if not (_text(destination) and _text(branch) and _match(SHA_RE, seed_tip) and _whole(issued_at)
            and _whole(expires_at) and expires_at > issued_at):
        raise ValueError("no grant from these facts")
    return dict(grant, mac=_sign(grant_key(config_dir, create=True), grant))


def grant_refusal(config_dir: Path, grant: Any, *, destination: str, attempt: str, branch: str, seed_tip: str,
                  at: int) -> str:
    """Why GRANT does not let this put in at epoch AT; "" where it does."""
    if not isinstance(grant, dict) or set(grant) != {*SIGNED, "mac"} or not _match(HEX64_RE, grant["mac"]) \
            or not _version(grant["version"]) or not _match(GRANT_ID_RE, grant["grant_id"]) \
            or not (_whole(grant["issued_at"]) and _whole(grant["expires_at"])):
        return "the starter's grant is malformed"
    try:
        signed = _sign(grant_key(config_dir), grant)
    except ValueError as x:
        return str(x)
    if not hmac.compare_digest(signed, grant["mac"]):
        return "the starter's grant is not signed by this host's key"
    for field, want in (("attempt", attempt), ("destination", destination), ("branch", branch), ("seed_tip", seed_tip)):
        if grant[field] != want:
            return "the starter's grant is for another %s" % field.replace("_", " ")
    return "" if at < grant["expires_at"] else "the starter's grant expired"


# ---- the admission

def admit_put(doc: dict[str, Any], *, config_dir: Path, destination: str, attempt: str, branch: str, seed_tip: str,
              job_id: str, entry_id: str, grant: Any, attended: Any, at: int, host: str,
              ) -> tuple[str, Optional[dict[str, Any]], str]:
    """A build's put of ATTEMPT judged against the receipts DOC: ("admit", its new receipt, ""), ("same", the receipt
    it made before, "") for that very put sent again (its job may have ended since: `terminal`), or ("refuse", None,
    why). The put needs the starter's GRANT, or a person at the keyboard: ATTENDED is True, and any other value is
    unattended. One attempt is one seed, so a receipt for another destination refuses it too, a seal before all."""
    try:
        key = idea_key(attempt)
    except ValueError as x:
        return "refuse", None, str(x)
    held = [(dest, rows[attempt]) for dest, rows in doc["receipts"].items() if attempt in rows]
    for dest, old in sorted(held, key=lambda x: x[1]["state"] != "sealed"):
        if old["state"] == "sealed":
            return "refuse", None, "idea %s attempt %s is sealed (%s)" % (key, attempt, old["why"])
        if old["authority"] == "manual":
            by = grant is None and attended is True
        else:
            by = isinstance(grant, dict) and grant.get("grant_id") == old["grant_id"]
        if by and [dest, old["entry_id"], old["branch"], old["seed_tip"]] == [destination, entry_id, branch, seed_tip]:
            return "same", copy.deepcopy(old), ""
        return "refuse", None, "idea %s attempt %s is admitted already, as job %s" % (key, attempt, old["job_id"])
    if grant is not None:
        why = grant_refusal(config_dir, grant, destination=destination, attempt=attempt, branch=branch, seed_tip=seed_tip, at=at)
        if why:
            return "refuse", None, why
    elif attended is not True:
        return "refuse", None, "an unattended put of idea %s needs the starter's grant" % key
    row = {"version": VERSION, "destination": destination, "attempt": attempt, "idea_key": key, "state": "admitted",
           "branch": branch, "seed_tip": seed_tip, "job_id": job_id, "entry_id": entry_id,
           "authority": "manual" if grant is None else "grant", "grant_id": None if grant is None else grant["grant_id"],
           "admitted_at": at, "admitted_by": host}
    if not _text(destination) or not row_ok(row, destination, attempt):
        return "refuse", None, "the put's facts make no receipt"
    return "admit", row, ""
