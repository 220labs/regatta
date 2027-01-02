"""Board and CLI idea capture (idea-entry S17): `sparks drop`, durable token capture proof, and receipts.

Capture alone — files an idea into Sparks' inbox and starts nothing.
- Board `POST /action` (verified Origin + per-serve token, attended): drops with `--source board` and
  stores a durable MAC-bound token capture proof in `<actions>.idea-proofs.json` (mode 0600) for
  idea-start S13 to judge (`load_proofs`, `verify_proof`, `find_proof`).
- Room event (`signed=False`, owner viewer): drops with `--source room` on the deploying host only,
  stores `token_verified=False`, and never returns `queued` (a room capture's start word only asks).
- Unverified local log line (`signed=True`, not handed by the current POST and no verified pending
  retry): drops with `--source board_log` and `token_verified=False`.
- `regatta helm idea "<text>"`: drops with `--source cli` (or `--source editor`), never forging
  `board` or `room`, and returns a `refused`, `yours`, or `kept` receipt (`cli` is not an own-capture
  road in `backlog_ideas.start_state`, and the label `editor` alone grants nothing).
- `regatta helm idea --editor-act` (idea-entry S10): the VS Code extension's `regatta.idea` hands one act on
  stdin (`EDITOR_ACT_FIELDS`), used once. Where the act came from a focused local window a moment ago, and the
  caller is no unattended run and no agent's shell, the filed record's road is `EDITOR_ROAD`, the attended
  editor evidence idea-start S13 judges; any other act files on the plain `editor` road and only asks.
- Board `POST /idea-audio` (idea-entry S9: the same Origin and token, a WAV of `IDEA_AUDIO_MAX` bytes at most): drops
  the sound with `sparks drop --audio --source board`. Its proof's road is `AUDIO_ROAD`, bound to the upload's own
  digest. Nobody has read its words here, so it is only ever `kept`, its `held` is unjudged, and Sparks stamps it `spoken`.

Receipt states (R1, R9, R24):
- `queued`: filed in Sparks on an own capture road with a parsed start request and no held act.
- `yours`: filed in Sparks, with keel's held floor naming owner steps (`buy`, `send`, `publish`,
  `delete`, `schedule`, `deploy`, `other`); nothing runs those acts.
- `kept`: filed in Sparks without an eligible start request (plain idea, room/unattended capture,
  unparsed/trailing start word, or held-act floor unavailable). Its detail says "may be filed" where the
  drop's outcome is unknown (timed out, killed, or an answer that does not read): never dropped again.
- `refused`: rejected before drop or after the single retry of a transient drop failure.
- `retry`: transient drop failure on the first attempt; retried once on the next drain pass.
- `not drained`: the POST's drain had too little time left; nothing ran and the same id may be sent again.

A proof shows that a process of this login handed over a press of the served page (or an editor's act), never that
the owner made it: such a process can read the key and the page's token, and write an act, too. S13 never takes a board
press as the owner's yes. It does take an attended editor record, by the owner's split of 2026-12-27, with that limit
standing: what such a forged record could start is bounded by S16's caps alone.

The store and its key never leave this host. A backlog host that has no record of an editor's act asks the host that has
(`peer_proof`, idea-start S29): the drop's file name and digests go there, and what the record says of itself comes back.

A `dropping` record is saved before each drop, so a drain killed in the middle is never run again.

No raw idea text, note title, slug or filesystem path ever enters a board receipt.
"""
import contextlib
import datetime as dt
import fcntl
import functools
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any, BinaryIO, Callable, Collection, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import board_input
import durable
import helmlib

IDEA_TEXT_MAX = 4000
IDEA_KEY_MAX = 128
IDEA_START_MAX = 120
IDEA_AUDIO_MAX = 10_000_000   # the page stops at five minutes: 9.6 MB of its 16 kHz, 16-bit mono
IDEA_RETRY_MAX = 1
DROP_TIMEOUT = 30
DROP_MIN_BUDGET = 10.0
DROP_UNKNOWN = "may be filed: look in Sparks before saying it again"   # the drop may have run: never repeated
INBOX_AWAY = ("sparks drop: inbox folder is missing", "sparks drop: no inbox configured")   # exit 2, but it may come back
ROOM_IDEA_AGE = 7 * 86400   # a room idea first drained later than this is refused: another host may have filed it
PROOF_VERSION = 1
VERIFY_BIND_PREFIX = "idea-bind:"
UNCLAIMED = "unclaimed"   # a pending proof's state: the shared board gave no claim, so no drop was tried
RECEIPT_STATES = ("queued", "refused", "yours", "kept")
CLI_ROADS = ("cli", "editor")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
ROAD_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
PATH_RE = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*://\S+|[\w.-]+@[\w-]+(?:\.[\w-]+)+:\S*|(?<![\w.~])~?/[^\s:;,'\")]+)")
URL_RE = re.compile(r'^https?://[^\s<>"\'`]+$')
PROOF_MAC_FIELDS = (
    "id", "status", "road", "source", "token_verified", "token_digest",
    "origin", "host", "at", "received_at", "start", "text_sha256",
    "file_sha256", "drop_file", "drop_path_sha256", "held", "state", "tries",
)
PROOF_STATUSES = ("filed", "pending", "refused", "dropping")
CAPTURE_FIELDS = ("token_digest", "origin", "received_at", "text_sha256", "start")
PROOF_OPTIONAL_FIELDS = ("publisher_claim", "superseding")
EDITOR_ROAD = "editor (attended)"   # a proof record's road where the editor's act was attended; plain `editor` where not
AUDIO_ROAD = "board recording (signed)"   # a recording's proof: its text_sha256 is the upload's digest, as its file_sha256 is
RECORDING_PREFIX = "helm-idea-"
AUDIO_FILED = "filed in Sparks as a recording; whisper reads its words at the next pass — nothing started"
PEER_PROOF_VERSION = 1
PEER_ASKS = ("drop_file", "file_sha256", "drop_path_sha256")
PEER_SAYS = ("host", "source", "road", "held", "state")
DROP_FILE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6}-drop-[0-9a-f]{8}\.txt")   # startword.run_drop's name for a text
EDITOR_ACT_VERSION = 1
EDITOR_ACT_FIELDS = frozenset(("version", "id", "text", "at", "focused", "remote"))
EDITOR_ACT_BYTES = 65536   # 4,000 characters, each a JSON escape pair at worst, with room
EDITOR_ACT_FRESH = 120.0   # seconds from Enter in the text box to this process
EDITOR_ID_RE = re.compile(r"editor-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def _num(v: Any) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def _err_word(exc: BaseException) -> str:
    return str(exc) if isinstance(exc, durable.Unread) else type(exc).__name__


def scrub(text: Any) -> str:
    """Strip paths, URLs and remotes from a diagnostic before putting it on a receipt."""
    return PATH_RE.sub("…", str(text or ""))[:200]


def clean_url(raw: Any) -> Optional[str]:
    u = raw.strip() if isinstance(raw, str) else ""
    return u if URL_RE.match(u) else None


def unattended_marker() -> Optional[str]:
    """Match `sparks drop`'s unattended check so capture proof and receipts never diverge from drop."""
    try:
        marker = helmlib._common().unattended_caller()
        if marker:
            return str(marker)
    except (ImportError, AttributeError, OSError, SystemExit):
        for name in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
            if os.environ.get(name):
                return "%s=%s" % (name, os.environ[name])
    for name in ("WEEKLY_RUN", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
        if os.environ.get(name):
            return "%s=%s" % (name, os.environ[name])
    if os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "0":
        return "CLAUDE_CODE_SESSION_ATTENDED=0"
    return None


def _text_sha256(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def token_proof(env: Dict[str, Any], token: str, origin: str, received_at: float) -> Dict[str, Any]:
    """Per-POST token capture metadata attached to the local `actions.jsonl` act (never the raw token)."""
    eid = str(env.get("id") or "").strip()
    raw_text = env.get("text")
    text_digest = None
    if isinstance(raw_text, str):
        # the text as the log keeps it (board_input.append_action writes a lone surrogate as "?"), so the drain's line matches
        text_digest = _text_sha256(raw_text.encode("utf-8", "replace").decode("utf-8"))
    start_val, start_err = _validate_start(env.get("start"))
    if start_err:
        start_val = None
    origin_s = str(origin or "").strip()
    digest = hashlib.sha256(
        b"helm-idea-token\0" + token.encode("utf-8", "replace") + b"\0" + eid.encode("utf-8", "replace")
        + b"\0" + origin_s.encode("utf-8", "replace") + b"\0" + (text_digest or "").encode("utf-8")
        + b"\0" + (start_val or "").encode("utf-8", "replace")
    ).hexdigest()
    return {
        "version": PROOF_VERSION,
        "road": "board (signed)",
        "origin": origin_s,
        "token_digest": digest,
        "received_at": float(received_at),
        "host": helmlib.host(),
        "text_sha256": text_digest,
        "start": start_val,
    }


def prepare_post_action(ev: Dict[str, Any], token: str, origin: str, received_at: float) -> None:
    """Strip any client-supplied capture proof and attach a fresh token_proof on `kind == 'idea'`."""
    ev.pop("capture_proof", None)
    if str(ev.get("kind") or "").strip() == "idea":
        raw_start = ev.get("start")
        if isinstance(raw_start, str):
            try:
                raw_start.encode("utf-8")
            except UnicodeEncodeError:
                # board_input.append_action encodes lone surrogates to "?", which startword._toks strips;
                # keep start invalid in JSON so drain_idea refuses it immediately rather than parsing "now?".
                ev["start"] = "\x00"
        ev["capture_proof"] = token_proof(ev, token, origin, received_at)


def post_envelope(raw: Dict[str, Any], token: str, origin: str, received_at: Optional[float] = None) -> Dict[str, Any]:
    """Normalize a local `POST /action` envelope and stamp `capture_proof` when `kind == 'idea'`."""
    recv_at = time.time() if received_at is None else float(received_at)
    eid = str(raw["id"]).strip().encode("utf-8", "replace").decode("utf-8")
    ev = dict(raw, id=eid, road="board (signed)", received_at=recv_at)
    ev.pop("token", None)
    prepare_post_action(ev, token, origin, recv_at)
    return ev


def verified_args(valid: Sequence[Dict[str, Any]]) -> List[str]:
    """Build `verified` arguments for `act_drain_fresh`: per-POST bindings for ideas, bare ids otherwise."""
    return [
        verified_binding(ev) if str(ev.get("kind") or "").strip() == "idea" else str(ev["id"])
        for ev in valid
    ]


def verified_binding(ev: Dict[str, Any]) -> str:
    """Encode a per-POST binding passed to `act_drain_fresh` (no raw serve token or idea text)."""
    eid = str(ev.get("id") or "").strip()
    cap = ev.get("capture_proof")
    if not isinstance(cap, dict):
        return eid
    payload = {
        "id": eid,
        "token_digest": cap.get("token_digest"),
        "origin": cap.get("origin"),
        "received_at": cap.get("received_at"),
        "text_sha256": cap.get("text_sha256"),
        "start": cap.get("start"),
    }
    return VERIFY_BIND_PREFIX + json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)


def parse_verified_bindings(verified: Optional[Iterable[str]]) -> Dict[str, Dict[str, Any]]:
    """Parse `verified_binding()` entries passed through `act_drain(verified=...)`; bare ids are ignored."""
    out: Dict[str, Dict[str, Any]] = {}
    for item in verified or ():
        s = str(item or "").strip()
        if not s.startswith(VERIFY_BIND_PREFIX):
            continue
        try:
            obj = json.loads(s[len(VERIFY_BIND_PREFIX):])
        except ValueError:
            obj = None
        if not isinstance(obj, dict):
            continue
        eid = obj.get("id")
        if (isinstance(eid, str) and eid and isinstance(obj.get("token_digest"), str)
                and HEX64_RE.fullmatch(obj["token_digest"])
                and isinstance(obj.get("origin"), str) and URL_RE.match(obj["origin"])
                and _num(obj.get("received_at"))):
            out[eid] = obj
    return out


def _valid_cap_meta(meta: Any, text_sha: str, start_arg: Optional[str]) -> bool:
    """True when `meta` holds complete, consistent token capture fields bound to `(text_sha, start_arg)`."""
    if not isinstance(meta, dict):
        return False
    if not (isinstance(meta.get("token_digest"), str) and HEX64_RE.fullmatch(meta["token_digest"])):
        return False
    if not (isinstance(meta.get("origin"), str) and URL_RE.match(meta["origin"])):
        return False
    if not _num(meta.get("received_at")):
        return False
    if meta.get("text_sha256") != text_sha:
        return False
    if meta.get("start") != start_arg:
        return False
    return True


def matches_binding(env: Dict[str, Any], bind: Dict[str, Any]) -> bool:
    """True when an `actions.jsonl` envelope matches the exact `POST /action` binding."""
    if not isinstance(env, dict) or str(env.get("kind") or "").strip() != "idea":
        return False
    if str(env.get("id") or "").strip() != bind.get("id"):
        return False
    if env.get("road") != "board (signed)":
        return False
    cap = env.get("capture_proof")
    if not isinstance(cap, dict):
        return False
    for field in ("token_digest", "origin", "received_at", "text_sha256", "start"):
        if cap.get(field) != bind.get(field):
            return False
    raw_text = env.get("text")
    if isinstance(raw_text, str):
        try:
            if _text_sha256(raw_text) != bind.get("text_sha256"):
                return False
        except UnicodeEncodeError:
            if bind.get("text_sha256") is not None:
                return False
    elif bind.get("text_sha256") is not None:
        return False
    start_val, start_err = _validate_start(env.get("start"))
    if not start_err and start_val != bind.get("start"):
        return False
    return True


def _pending_view(proof: Dict[str, Any]) -> Dict[str, Any]:
    """Capture fields for envelope selection; the original record still proves the unfiled claim's outcome.

    Call only with a verified record. This view is neither a stored proof nor independently MAC-verified."""
    if proof.get("status") == "pending" and "superseding" in proof:
        return dict(proof, **proof["superseding"], token_verified=True)
    return proof


def matches_proof(env: Dict[str, Any], proof: Dict[str, Any]) -> bool:
    """True when an `actions.jsonl` or room envelope matches a MAC-verified proof record."""
    if not isinstance(env, dict) or not isinstance(proof, dict):
        return False
    proof = _pending_view(proof)
    if str(env.get("kind") or "").strip() != "idea":
        return False
    if str(env.get("id") or "").strip() != proof.get("id"):
        return False
    text, text_err = _validate_text(env.get("text"))
    if text_err or text is None or _text_sha256(text) != proof.get("text_sha256"):
        return False
    start_val, start_err = _validate_start(env.get("start"))
    if start_err:
        return False
    if proof.get("status") == "filed":
        if (start_val is None) != (proof.get("start") is None):
            return False
    elif start_val != proof.get("start"):
        return False
    if proof.get("token_verified") is True:
        if env.get("road") != "board (signed)":
            return False
        cap = env.get("capture_proof")
        if not isinstance(cap, dict):
            return False
        for field in ("token_digest", "origin", "received_at", "text_sha256"):
            if cap.get(field) != proof.get(field):
                return False
        if cap.get("start") != start_val:
            return False
    elif proof.get("road") == "room" and env.get("road") == "board (signed)":
        return False
    return True


def proofs_path(actions_file: Path) -> Path:
    return Path(actions_file).with_suffix(".idea-proofs.json")


def proofs_initialized(actions_file: Path) -> Path:
    return Path(actions_file).with_suffix(".idea-proofs.initialized")


def proofs_key_path(actions_file: Path) -> Path:
    return Path(actions_file).with_suffix(".idea-proof-key")


@contextlib.contextmanager
def _proofs_locked(actions_file: Path) -> Any:
    p = Path(actions_file).with_suffix(".idea-proofs.lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def _proof_key(actions_file: Path, create: bool = True) -> Optional[bytes]:
    """Host-local 32-byte HMAC key beside `actions.jsonl` (mode 0600, created atomically via link)."""
    p = proofs_key_path(actions_file)
    if not os.path.lexists(p):
        if not create:
            return None
        if durable.stands(proofs_path(actions_file)) or durable.stands(proofs_initialized(actions_file)):
            raise durable.Unread("idea proof key is missing for existing proof store")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(".%s.%d.%s.tmp" % (p.name, os.getpid(), secrets.token_hex(4)))
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as fh:
            fh.write(os.urandom(32).hex() + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.link(str(tmp), str(p))
        except FileExistsError:
            _ = p  # another writer created the key first
        finally:
            tmp.unlink(missing_ok=True)
        durable.sync(p.parent)
    if os.path.islink(p):
        raise durable.Unread("idea proof key is a symlink")
    try:
        raw = p.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as exc:
        raise durable.Unread("idea proof key is unreadable") from exc
    if not HEX64_RE.fullmatch(raw):
        raise durable.Unread("idea proof key is unreadable")
    return bytes.fromhex(raw)


def _proof_mac(rec: Dict[str, Any], key: bytes) -> str:
    payload = {k: rec.get(k) for k in PROOF_MAC_FIELDS}
    for field in PROOF_OPTIONAL_FIELDS:   # existing proofs keep their original payload and MAC
        if field in rec:
            payload[field] = rec[field]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hmac.new(key, b"helm-idea-proof\0" + raw, hashlib.sha256).hexdigest()


def load_proofs(actions_file: Path) -> Dict[str, Any]:
    """Read the private capture-proof store strictly; raises `durable.Unread` when torn, lost, or key invalid."""
    had = durable.stands(proofs_initialized(actions_file))
    p = proofs_path(actions_file)
    if os.path.islink(p):
        raise durable.Unread("idea proofs file is a symlink")
    data = durable.read(p)
    kp = proofs_key_path(actions_file)
    key_stands = durable.stands(kp)
    if data is None:
        if had:
            raise durable.Unread("idea proofs file is gone after initialization")
        if key_stands:
            _proof_key(actions_file, create=False)
        return {"version": PROOF_VERSION, "proofs": {}}
    if (not isinstance(data, dict) or type(data.get("version")) is not int
            or data.get("version") != PROOF_VERSION
            or not isinstance(data.get("proofs"), dict)):
        raise durable.Unread("idea proofs file has an invalid schema")
    key = _proof_key(actions_file, create=False)
    if key is None:
        raise durable.Unread("idea proof key is missing for existing proof store")
    return data


def _save_proof_unlocked(
    actions_file: Path,
    store: Dict[str, Any],
    eid: str,
    build: Callable[[bytes], Dict[str, Any]],
) -> Dict[str, Any]:
    """Write one proof record while the caller holds `_proofs_locked(actions_file)`."""
    key = _proof_key(actions_file, create=True)
    assert key is not None
    rec = build(key)
    store["proofs"][eid] = rec
    text = json.dumps(store, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    durable.write(proofs_path(actions_file), text, proofs_initialized(actions_file))
    return rec


def verify_proof(record: Any, actions_file: Path) -> bool:
    """Verify a stored capture proof's MAC and closed schema (entry point for idea-start S13)."""
    if not isinstance(record, dict) or set(record) - set(PROOF_OPTIONAL_FIELDS) != set(PROOF_MAC_FIELDS) | {"mac"}:
        return False
    if "publisher_claim" in record and (not isinstance(record["publisher_claim"], str)
                                      or not re.fullmatch(r"[0-9a-f]{32}", record["publisher_claim"])):
        return False
    status = record.get("status")
    if "superseding" in record:
        cap = record["superseding"]
        if (status != "pending" or record.get("state") != "retry" or not isinstance(cap, dict)
                or set(cap) != set(CAPTURE_FIELDS) or not isinstance(cap.get("text_sha256"), str)
                or not HEX64_RE.fullmatch(cap["text_sha256"]) or _validate_start(cap.get("start"))[1]
                or not _valid_cap_meta(cap, cap["text_sha256"], cap.get("start"))):
            return False
    if (status not in PROOF_STATUSES
            or not isinstance(record.get("token_verified"), bool)
            or type(record.get("tries")) is not int or record["tries"] < 1
            or not isinstance(record.get("text_sha256"), str)
            or not HEX64_RE.fullmatch(record["text_sha256"])):
        return False
    if record["token_verified"]:
        if (record.get("road") not in ("board (signed)", AUDIO_ROAD) or record.get("source") != "board"
                or not isinstance(record.get("token_digest"), str)
                or not HEX64_RE.fullmatch(record["token_digest"])
                or not isinstance(record.get("origin"), str) or not URL_RE.match(record["origin"])
                or not _num(record.get("received_at"))):
            return False
        if record["road"] == AUDIO_ROAD and (record.get("start") is not None or (
                status == "filed" and record.get("file_sha256") != record["text_sha256"])):
            return False
    elif record.get("road") == AUDIO_ROAD:
        return False
    elif record.get("road") == EDITOR_ROAD and (
            record.get("source") != "editor" or status != "filed" or not _num(record.get("received_at"))):
        return False
    if status == "filed":
        if (not isinstance(record.get("drop_file"), str) or not record["drop_file"].strip()
                or not isinstance(record.get("file_sha256"), str)
                or not HEX64_RE.fullmatch(record["file_sha256"])
                or not isinstance(record.get("drop_path_sha256"), str)
                or not HEX64_RE.fullmatch(record["drop_path_sha256"])):
            return False
    mac = record.get("mac")
    if not isinstance(mac, str) or not HEX64_RE.fullmatch(mac):
        return False
    try:
        key = _proof_key(actions_file, create=False)
    except (OSError, durable.Unread):
        return False
    if key is None:
        return False
    try:
        expected = _proof_mac(record, key)
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(mac, expected)


def find_proof(
    actions_file: Path,
    *,
    eid: Optional[str] = None,
    drop_file: Optional[str] = None,
    file_sha256: Optional[str] = None,
    status: str = "filed",
) -> Optional[Dict[str, Any]]:
    """Look up a verified proof conjunctively by event id and/or `(drop_file, file_sha256)` for idea-start S13."""
    if (eid is None and drop_file is None and file_sha256 is None) or status not in PROOF_STATUSES:
        return None
    try:
        store = load_proofs(actions_file)
    except (OSError, durable.Unread):
        return None
    proofs = store.get("proofs") or {}
    if eid is not None:
        rec = proofs.get(eid)
        candidates: Iterable[Any] = (rec,) if isinstance(rec, dict) and rec.get("id") == eid else ()
    else:
        candidates = proofs.values()
    matches: List[Dict[str, Any]] = []
    for rec in candidates:
        if not isinstance(rec, dict) or rec.get("status") != status:
            continue
        if eid is not None and rec.get("id") != eid:
            continue
        if drop_file is not None and rec.get("drop_file") != drop_file:
            continue
        if file_sha256 is not None and rec.get("file_sha256") != file_sha256:
            continue
        if verify_proof(rec, actions_file):
            matches.append(dict(rec))
    return matches[0] if len(matches) == 1 else None


def actions_path() -> Path:
    """This login's action log, which the proofs lie beside."""
    if os.environ.get("HELM_ACTIONS_FILE"):
        return Path(os.environ["HELM_ACTIONS_FILE"])
    return Path(os.environ.get("HELM_STATE_DIR") or Path.home() / ".local/state/helm") / "actions.jsonl"


def proof_ask(drop_file: Any, file_sha256: Any, drop_path_sha256: Any) -> Optional[Dict[str, Any]]:
    """What asks another host for one record, or None: `sparks drop`'s own file name, which holds no word of an idea, and
    two digests."""
    ask = {"version": PEER_PROOF_VERSION, "drop_file": drop_file, "file_sha256": file_sha256, "drop_path_sha256": drop_path_sha256}
    return ask if _reads_ask(ask) else None


def _reads_ask(ask: Any) -> bool:
    return (isinstance(ask, dict) and set(ask) == {"version", *PEER_ASKS}
            and type(ask["version"]) is int and ask["version"] == PEER_PROOF_VERSION
            and all(isinstance(ask[k], str) for k in PEER_ASKS) and bool(DROP_FILE_RE.fullmatch(ask["drop_file"]))
            and all(HEX64_RE.fullmatch(ask[k]) for k in PEER_ASKS[1:]))


def peer_proof(ask: Any) -> Dict[str, Any]:
    """This host's whole answer to `proof_ask`: ASK again, and `PEER_SAYS` of the one attended editor record this host's own
    key verifies for that file, digest and path; None in each where there is none. It writes nothing."""
    ok = _reads_ask(ask)
    rec = find_proof(actions_path(), drop_file=ask["drop_file"], file_sha256=ask["file_sha256"]) if ok else None
    if not rec or rec["road"] != EDITOR_ROAD or rec["drop_path_sha256"] != ask["drop_path_sha256"]:
        rec = {}
    return {"version": PEER_PROOF_VERSION, **{k: ask[k] if ok else None for k in PEER_ASKS}, **{k: rec.get(k) for k in PEER_SAYS}}


def peer_record(ask: Dict[str, Any], host: str, got: Any) -> Tuple[Dict[str, Any], str]:
    """`(record, "")` where GOT is HOST's whole answer to ASK with a record of its own, else `({}, why)`: a fixed sentence."""
    if not isinstance(got, dict) or set(got) != {*ask, *PEER_SAYS} or type(got["version"]) is not int or got["version"] != ask["version"]:
        return {}, "the host it was typed on gave an answer that is no proof"
    if any(got[k] != ask[k] for k in ask):
        return {}, "the host it was typed on answered about another note"
    if all(got[k] is None for k in PEER_SAYS):
        return {}, "the host it was typed on holds no attended proof of it"
    held = got["held"]
    if (not isinstance(got["host"], str) or got["source"] != "editor" or got["road"] != EDITOR_ROAD
            or got["state"] not in ("queued", "yours", "kept") or not isinstance(held, list) or not all(isinstance(h, str) for h in held)):
        return {}, "the host it was typed on gave an answer that is no proof"
    if re.sub(r"[^a-z0-9-]", "-", got["host"].lower()).strip("-") != host:   # as the core spells the name in the drop's sidecar
        return {}, "the proof of it names another host"
    return {k: got[k] for k in PEER_SAYS}, ""


def load_proof_lookup(actions_file: Path) -> Callable[[str], Optional[Dict[str, Any]]]:
    """Return a lazy `eid -> MAC-verified proof` lookup for `act_drain` envelope selection."""
    try:
        store = load_proofs(actions_file)
    except (OSError, durable.Unread):
        return lambda _eid: None
    proofs = store.get("proofs") or {}
    cache: Dict[str, Optional[Dict[str, Any]]] = {}

    def lookup(eid: str) -> Optional[Dict[str, Any]]:
        if eid not in cache:
            rec = proofs.get(eid)
            cache[eid] = (
                rec if (isinstance(rec, dict) and rec.get("id") == eid and verify_proof(rec, actions_file)) else None
            )
        return cache[eid]

    return lookup


@functools.lru_cache(maxsize=8)
def _sextant_lib(name: str, lib_dir: str) -> Any:
    path = Path(lib_dir) / (name + ".py")
    if not path.is_file():
        return None
    return helmlib._common().load_source("helm_idea_" + name, str(path))


def _load_sextant(name: str) -> Any:
    sparks = helmlib.peer("sparks")
    if not sparks:
        return None
    lib_dir = str(Path(sparks).parent.parent / "lib")
    try:
        return _sextant_lib(name, lib_dir)
    except (ImportError, OSError, SyntaxError, SystemExit):
        return None


def _held_acts(text: str) -> Tuple[Optional[List[str]], bool]:
    """Return `(sorted held acts, True)` via keel's held floor, or `(None, False)` when unreadable."""
    proposelib = _load_sextant("proposelib")
    if proposelib is None or not hasattr(proposelib, "held_floor"):
        return None, False
    try:
        found = proposelib.held_floor(text)
    except Exception:  # cq: broad-except keel or peer unavailable: fail closed without crashing capture
        return None, False
    if not isinstance(found, (set, list, tuple)):
        return None, False
    allowed = getattr(proposelib, "HELD", set())
    clean = sorted(h for h in found if isinstance(h, str) and (not allowed or h in allowed))
    return clean, True


def _detect_start_word(text: str, at: Optional[dt.datetime] = None) -> Tuple[bool, Optional[str], Optional[str]]:
    """Return `(found, strength, when)` from `startword.parse` using configured `sextant/start-word`, read as of `at`."""
    sw = _load_sextant("startword")
    if sw is None or not hasattr(sw, "parse"):
        return False, None, None
    try:
        common = helmlib._common()
    except (ImportError, OSError, SystemExit):
        common = None
    try:
        templates = sw.load_templates(common)
        parsed = sw.parse(text, templates, now=at)
    except Exception:  # cq: broad-except the idea is filed already: an unread start word only asks, never fails it
        return False, None, None
    if not isinstance(parsed, dict) or not parsed.get("found"):
        return False, None, None
    return True, parsed.get("strength"), parsed.get("when")


def start_template() -> Optional[str]:
    """The configured start-word template for the board, or None where it does not read."""
    try:
        sw = _load_sextant("startword")
        return str(sw.load_templates(helmlib._common())[0]) if sw is not None else None
    except Exception:  # cq: broad-except a torn config or parser costs the composer its word button, never the board
        return None


def _course_url(root_p: Optional[Path] = None) -> Optional[str]:
    """Read the published backlog Course URL locally without network calls."""
    candidates: List[Path] = []
    if root_p is not None:
        candidates.append(Path(root_p) / "overview" / "backlog.json")
    try:
        candidates.append(helmlib._common().CONFIG / "state/helm/backlog-course.json")
    except (ImportError, AttributeError, OSError, SystemExit):
        _ = candidates  # fall back to the board cache's backlog.json alone
    for p in candidates:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if not isinstance(data, dict):
            continue
        raw = (data.get("course") or {}).get("url") if isinstance(data.get("course"), dict) else data.get("url")
        url = clean_url(raw)
        if url:
            return url
    return None


def _validate_text(raw: Any) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(raw, str):
        return None, "idea text must be a string"
    if "\0" in raw:
        return None, "idea text contains a NUL byte"
    try:
        raw.encode("utf-8")
    except UnicodeEncodeError:
        return None, "idea text is not valid UTF-8"
    text = raw.strip()
    if not text:
        return None, "idea text is empty"
    if len(text) > IDEA_TEXT_MAX:
        return None, "idea text exceeds %d characters" % IDEA_TEXT_MAX
    return text, None


def _validate_start(raw: Any) -> Tuple[Optional[str], Optional[str]]:
    if raw is None or raw == "":
        return None, None
    if not isinstance(raw, str):
        return None, "start time must be a string"
    try:
        raw.encode("utf-8")
    except UnicodeEncodeError:
        return None, "start time is not valid UTF-8"
    s = raw.strip()
    if not s:
        return None, None
    if len(s) > IDEA_START_MAX or re.search(r"[\x00-\x1f\x7f]", s):
        return None, "invalid start time"
    return s, None


def _sparks_cmd() -> Tuple[Optional[List[str]], Optional[str]]:
    stub = os.environ.get("HELM_SPARKS")
    if stub:
        p = Path(stub)
        if not p.is_file():
            return None, "sparks stub not found"
        return ([str(p)] if os.access(str(p), os.X_OK) else [sys.executable, str(p)]), None
    exe = helmlib.peer("sparks")
    if not (exe and Path(exe).is_file()):
        return None, "sparks is not installed here"
    return [sys.executable, str(exe)], None


def _map_drop_error(stderr: str, stdout: str, rc: int) -> str:
    """Map `sparks drop` failure output to fixed path-free messages so receipts never leak local paths."""
    raw = (stderr or stdout or "").lower()
    for needle, msg in (
        ("reads audio only", "sparks drop: inbox reads audio only"),
        ("no inbox at ", "sparks drop: inbox folder is missing"),
        ("no inbox configured", "sparks drop: no inbox configured"),
        ("cannot read config", "sparks drop: config could not be read"),
        ("invalid --config", "sparks drop: invalid config path"),
        ("unrecognized --start", "sparks drop: unrecognized start time"),
        ("invalid --source", "sparks drop: invalid capture source"),
        ("--source memo requires", "sparks drop: inbox has not opted into starts"),
        ("empty text", "sparks drop: idea text is empty"),
        ("audio file not found", "sparks drop: the recording was not found"),
        ("unsupported audio type", "sparks drop: this audio type is not read"),
        ("not valid utf-8", "sparks drop: text is not valid UTF-8"),
        ("write failed", "sparks drop: write failed"),
        ("unknown argument", "sparks drop: invalid arguments"),
        ("given twice", "sparks drop: invalid arguments"),
        ("give exactly one", "sparks drop: invalid arguments"),
    ):
        if needle in raw:
            return msg
    return "sparks drop failed (exit %d)" % rc


def _run_drop(
    text: Optional[str],
    road: str,
    *,
    audio: Optional[str] = None,
    start: Optional[str] = None,
    config: Optional[str] = None,
    dry_run: bool = False,
    timeout: float = DROP_TIMEOUT,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], bool]:
    """Run `sparks drop --text - --source ROAD --json`, or `--audio AUDIO` for a recording's file.

    Returns `(parsed_json, error_msg, retryable)`.
    Exit 2 is a permanent refusal (`retryable=False`) but for an inbox or config that is away (`INBOX_AWAY`):
    sparks answers it before it writes. Another positive exit or an OSError is transient.
    A timeout, a child killed by a signal and exit 0 with unreadable stdout answer `DROP_UNKNOWN`, not
    retryable: the file may already be in the inbox.
    """
    unknown = "sparks drop did not answer" if dry_run else DROP_UNKNOWN
    base, err = _sparks_cmd()
    if err or not base:
        return None, err or "sparks is not installed here", False
    cmd = list(base) + ["drop"] + (["--audio", audio] if audio else ["--text", "-"]) + ["--source", road, "--json"]
    if start:
        cmd += ["--start", start]
    if config is not None:
        if not isinstance(config, str) or not config.strip() or "\0" in config:
            return None, "invalid --config path", False
        cmd += ["--config", config]
    if dry_run:
        cmd.append("--dry-run")
    try:
        res = subprocess.run(
            cmd, input=text or "", capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=max(1.0, float(timeout)), env=dict(os.environ, PYTHONUTF8="1"),
        )
    except subprocess.TimeoutExpired:
        return None, unknown, False
    except ValueError:
        return None, "sparks drop arguments are not valid UTF-8", False
    except OSError as exc:
        return None, "sparks drop could not run (%s)" % type(exc).__name__, True
    if res.returncode < 0:
        return None, unknown, False
    if res.returncode != 0:
        why = _map_drop_error(res.stderr or "", res.stdout or "", res.returncode)
        return None, why, res.returncode != 2 or why in INBOX_AWAY
    parsed = None
    for line in reversed((res.stdout or "").splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            parsed = obj
            break
    if not isinstance(parsed, dict) or not isinstance(parsed.get("path"), str) or not parsed["path"].strip():
        return None, unknown, False
    if not isinstance(parsed.get("source"), str) or not ROAD_RE.fullmatch(parsed["source"]):
        return None, unknown, False
    return parsed, None, False


def _start_as_sent(raw: Optional[str], sent: Any, now: float) -> Tuple[Optional[str], bool]:
    """`(start for the drop, its time has passed)`: a phrase such as "tomorrow at 9" counts from when it was sent.

    `sparks drop` reads a phrase against its own clock, and a drain may run days after the press."""
    if raw is None or not _num(sent) or not 0 < sent <= now:
        return raw, False
    sw = _load_sextant("startword")
    try:
        when = sw.parse_when(raw, now=dt.datetime.fromtimestamp(sent).replace(second=0, microsecond=0))
        if not when:
            return raw, False   # sparks refuses it in its own words
        dated = when[:1].isdigit()
        return when, dated and when < dt.datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M")
    except (AttributeError, TypeError, ValueError, OverflowError, OSError):
        return raw, False


def _word_as_sent(text: str, sent: Any, clock: float) -> Tuple[Optional[str], bool]:
    """`(start for the drop, its time has passed)` for a start word in the text that means another time by now.

    Sparks reads the words against the dropped file's own time, so "Cast off at 9" sent at 08:58 and dropped at
    09:03 would move a day. None leaves the words to Sparks: it reads them alike, or they trail (they only ask,
    and an explicit start would make a clause of them)."""
    if not _num(sent) or not 0 < sent <= clock:
        return None, False
    try:
        at, drop_at = (dt.datetime.fromtimestamp(t).replace(second=0, microsecond=0) for t in (sent, clock))
    except (ValueError, OverflowError, OSError):
        return None, False
    found, strength, when = _detect_start_word(text, at)
    if not found or strength != "clause" or not when or when == "unparsed":
        return None, False
    if when == _detect_start_word(text, drop_at)[2]:
        return None, False
    if when == "now":   # "tonight" said late: it meant the moment it was sent, not the moment of the drop
        when = at.strftime("%Y-%m-%d %H:%M")
    return when, when[:1].isdigit() and when < drop_at.strftime("%Y-%m-%d %H:%M")


def _read_dropped_file(drop_path: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Return `(file_name, file_sha256, drop_path_sha256)` for a real dropped file, or `(None, None, None)`."""
    p = Path(drop_path)
    try:
        if p.is_symlink() or not p.is_file():
            return None, None, None
        data = p.read_bytes()
        resolved = str(p.resolve())
    except OSError:
        return None, None, None
    return (
        p.name,
        hashlib.sha256(data).hexdigest(),
        hashlib.sha256(resolved.encode("utf-8", "surrogatepass")).hexdigest(),
    )


def idea_receipt(
    eid: Optional[str],
    state: str,
    *,
    key: str = "",
    why: Optional[str] = None,
    detail: Optional[str] = None,
    road: Optional[str] = None,
    owner_steps: Optional[Sequence[str]] = None,
    course: Optional[str] = None,
    at: Optional[float] = None,
    tries: Optional[int] = None,
    steps: Optional[Sequence[str]] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Build a canonical idea receipt (`queued`, `refused`, `yours`, `kept`, or `retry`)."""
    now = time.time() if at is None else float(at)
    rec: Dict[str, Any] = {
        "kind": "idea",
        "status": state,
        "state": state,
        "at": now,
    }
    if eid is not None:
        rec["id"] = eid
        rec["key"] = key
        rec["steps"] = list(steps) if steps is not None else ["sent", "drained", state]
    if road:
        rec["road"] = road
    if owner_steps:
        rec["owner_steps"] = list(owner_steps)
    if detail:
        rec["detail"] = scrub(detail)
    if why:
        rec["why"] = scrub(why)
    if course:
        u = clean_url(course)
        if u:
            rec["course"] = u
    if tries is not None:
        rec["tries"] = int(tries)
    if dry_run:
        rec["dry_run"] = True
    return rec


def classify_capture(
    text: str,
    drop_source: str,
    explicit_start: Optional[str],
    own_capture: bool,
) -> Tuple[str, str, List[str], bool]:
    """Return `(state, detail, owner_steps, start_heard)` for a filed idea.

    Capture itself starts nothing; `queued` means an own-capture start request passed held-act checks
    and is queued for Sparks' proposal pass, `yours` means keel's held floor found owner-only acts,
    and `kept` means filed in Sparks to ask as a normal proposal (including room/unattended start words).
    """
    held, held_ok = _held_acts(text)
    sw_found, sw_strength, sw_when = _detect_start_word(text)
    start_heard = bool(explicit_start or sw_found)
    eligible_word = bool(explicit_start or (sw_found and sw_strength == "clause" and sw_when and sw_when != "unparsed"))
    if held_ok and held:
        return (
            "yours",
            "filed in Sparks; owner steps stay yours (%s) — nothing started" % ", ".join(held),
            held,
            start_heard,
        )
    if not held_ok:
        return "kept", "filed in Sparks; kept for proposal — nothing started", [], start_heard
    if own_capture and eligible_word:
        return "queued", "filed in Sparks; queued for proposal — nothing started", [], start_heard
    if drop_source == "room" and start_heard:
        return "kept", "filed in Sparks from room; start word only asks — nothing started", [], start_heard
    if drop_source == "unattended" and start_heard:
        return "kept", "filed in Sparks unattended; start word only asks — nothing started", [], start_heard
    if not own_capture and start_heard:
        return "kept", "filed in Sparks; unverified road only asks — nothing started", [], start_heard
    return "kept", "filed in Sparks; kept for proposal — nothing started", [], start_heard


def _clean_key(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s or "\n" in s or "\r" in s or "\0" in s:
        return ""
    return s[:IDEA_KEY_MAX]


def _make_proof_record(
    *,
    eid: str,
    status: str,
    road: str,
    source: str,
    token_verified: bool,
    cap_meta: Dict[str, Any],
    now: float,
    start: Optional[str],
    text_sha256: str,
    file_sha256: Optional[str],
    drop_file: Optional[str],
    drop_path_sha256: Optional[str],
    held: Sequence[str],
    state: str,
    key: bytes,
    tries: int = 1,
    publisher_claim: Optional[str] = None,
) -> Dict[str, Any]:
    rec: Dict[str, Any] = {
        "id": eid,
        "status": status,
        "road": road,
        "source": source,
        "token_verified": bool(token_verified),
        "token_digest": cap_meta.get("token_digest") if isinstance(cap_meta.get("token_digest"), str) else None,
        "origin": cap_meta.get("origin") if isinstance(cap_meta.get("origin"), str) else None,
        "host": helmlib.host(),
        "at": float(now),
        "received_at": cap_meta.get("received_at") if _num(cap_meta.get("received_at")) else None,
        "start": start,
        "text_sha256": text_sha256,
        "file_sha256": file_sha256,
        "drop_file": drop_file,
        "drop_path_sha256": drop_path_sha256,
        "held": list(held),
        "state": state,
        "tries": int(tries),
    }
    if publisher_claim is not None:
        rec["publisher_claim"] = publisher_claim
    rec["mac"] = _proof_mac(rec, key)
    return rec


def _restore_filed(
    eid: str,
    key: str,
    existing: Dict[str, Any],
    bstate: Dict[str, Any],
    now: float,
    course: Optional[str],
) -> bool:
    state = existing.get("state") if existing.get("state") in RECEIPT_STATES else "kept"
    held = existing.get("held") if isinstance(existing.get("held"), list) else []
    road = existing.get("source") if isinstance(existing.get("source"), str) else None
    detail = ("filed in Sparks; owner steps stay yours (%s) — nothing started" % ", ".join(held)
              if state == "yours" and held else "filed in Sparks — nothing started")
    bstate["receipts"][eid] = idea_receipt(
        eid, state, key=key, road=road, owner_steps=held, detail=detail, course=course, at=now,
    )
    bstate["drained"][eid] = now
    return True


def _resolve_road(
    eid: str,
    env: Dict[str, Any],
    signed: bool,
    binds: Dict[str, Dict[str, Any]],
    existing: Optional[Dict[str, Any]],
    actions_file: Path,
    text_sha: str,
    start_arg: Optional[str],
    tries: int,
    now: float,
    unattended: Optional[str],
) -> Tuple[Optional[str], bool, Dict[str, Any], bool]:
    """Return `(drop_road, token_verified, cap_meta, is_post_bound)`; `drop_road=None` defers."""
    if not signed:
        return "room", False, {}, False
    bind = binds.get(eid)
    is_post_bound = bind is not None and matches_binding(env, bind)
    pending = (_pending_view(existing) if isinstance(existing, dict) and verify_proof(existing, actions_file)
               else {})
    is_pending_verified = (
        pending.get("status") == "pending" and pending.get("token_verified") is True
        and pending.get("text_sha256") == text_sha and pending.get("start") == start_arg
    )
    got = env.get("received_at")
    if tries == 0 and not is_post_bound and not is_pending_verified and _num(got) and 0 <= now - float(got) < 960:
        return None, False, {}, False
    if unattended:
        if is_pending_verified:
            return None, False, {}, False
        return "board_log", False, {}, is_post_bound
    if is_post_bound:
        cap = env.get("capture_proof")
        if _valid_cap_meta(cap, text_sha, start_arg):
            return "board", True, dict(cap), True
        return "board_log", False, {}, False
    if is_pending_verified:
        meta = {field: pending.get(field) for field in CAPTURE_FIELDS}
        if _valid_cap_meta(meta, text_sha, start_arg):
            return "board", True, meta, False
    return "board_log", False, {}, False


def _save_unfiled_unlocked(
    actions_file: Path,
    store: Dict[str, Any],
    eid: str,
    status: str,
    road: str,
    source: str,
    ok: bool,
    cap_meta: Dict[str, Any],
    now: float,
    start_arg: Optional[str],
    text_sha: str,
    state: str,
    tries: int,
    publisher_claim: Optional[str] = None,
) -> bool:
    try:
        _save_proof_unlocked(actions_file, store, eid, lambda k: _make_proof_record(
            eid=eid, status=status, road=road, source=source, token_verified=ok,
            cap_meta=cap_meta if ok else {}, now=now, start=start_arg, text_sha256=text_sha,
            file_sha256=None, drop_file=None, drop_path_sha256=None, held=(), state=state,
            key=k, tries=tries, publisher_claim=publisher_claim,
        ))
        return True
    except (OSError, durable.Unread) as exc:
        print("helm: %s idea proof not saved (%s)" % (status, type(exc).__name__), file=sys.stderr)
        return False


def _check_existing(
    eid: str,
    key: str,
    text_sha: str,
    start_arg: Optional[str],
    existing: Any,
    actions_file: Path,
    bstate: Dict[str, Any],
    now: float,
    course: Optional[str],
    finish: Callable[..., bool],
    post_bound: bool,
) -> Optional[bool]:
    """Handle a pre-existing proof record; returns bool when settled, or None to proceed with retry.

    A POST-bound envelope may replace a `pending` record's text and start (nothing was filed, and the owner
    just pressed the edited words); an unbound line never does."""
    if not isinstance(existing, dict) or existing.get("id") != eid or not verify_proof(existing, actions_file):
        return finish("refused", why="idea proof record failed verification")
    status = existing.get("status")
    if status == "pending" and post_bound:
        return None
    existing = _pending_view(existing)
    if existing.get("text_sha256") != text_sha:
        return finish("refused", why="duplicate idea id with different text")
    if status == "pending" and existing.get("start") != start_arg:
        return finish("refused", why="duplicate idea id with different start time")
    if status == "filed":
        if (existing.get("start") is None) != (start_arg is None):
            return finish("refused", why="duplicate idea id with different start time")
        return _restore_filed(eid, key, existing, bstate, now, course)
    if status == "dropping":   # an earlier drain ended between its drop and the record of it
        return finish("kept", detail=DROP_UNKNOWN, road=existing.get("source"), tries=existing.get("tries"))
    if status == "refused":
        road_old = existing.get("source") if isinstance(existing.get("source"), str) else None
        return finish("refused", why="idea drop previously refused", road=road_old, tries=existing.get("tries"))
    return None


def _settle_failed(
    actions_file: Path,
    store: Dict[str, Any],
    eid: str,
    road: str,
    tok_ok: bool,
    signed: bool,
    cap_meta: Dict[str, Any],
    now: float,
    start_arg: Optional[str],
    text_sha: str,
    prev_tries: int,
    err: Optional[str],
    retryable: bool,
    finish: Callable[..., bool],
    publisher_claim: Optional[str] = None,
) -> bool:
    """A drop that filed nothing: `retry` once where the failure may pass, else `refused`."""
    tries_now = prev_tries + 1
    if retryable and prev_tries < IDEA_RETRY_MAX:
        saved = _save_unfiled_unlocked(
            actions_file, store, eid, "pending", "board (signed)" if tok_ok else road, road, tok_ok,
            cap_meta, now, start_arg, text_sha, "retry", tries_now, publisher_claim,
        )
        if not saved:
            return finish("refused", why="drop failed and retry state could not be saved", road=road, tries=tries_now)
        return finish("retry", why=err or "sparks drop failed", road=road, tries=tries_now, drain=False)
    _save_unfiled_unlocked(
        actions_file, store, eid, "refused", "board (signed)" if signed else "room", road, False,
        {}, now, start_arg, text_sha, "refused", tries_now, publisher_claim,
    )
    prefix = "drop failed after retry: " if prev_tries >= IDEA_RETRY_MAX and retryable else ""
    return finish("refused", why=prefix + (err or "sparks drop failed"), road=road, tries=tries_now)


def _drain_locked(
    eid: str,
    key: str,
    text: str,
    text_sha: str,
    start_arg: Optional[str],
    env: Dict[str, Any],
    bstate: Dict[str, Any],
    now: float,
    signed: bool,
    course: Optional[str],
    binds: Dict[str, Dict[str, Any]],
    actions_file: Path,
    unatt: Optional[str],
    deadline: Optional[float],
    finish: Callable[..., bool],
    too_old: bool,
    sent: Any,
    publisher_claim: Optional[str] = None,
) -> bool:
    """Serialized under `_proofs_locked(actions_file)` so concurrent cache roots never double-drop."""
    try:
        store = load_proofs(actions_file)
    except (OSError, durable.Unread) as exc:
        return finish("refused", why="idea proof store unreadable (%s)" % _err_word(exc))
    existing = (store.get("proofs") or {}).get(eid)
    if existing is not None:
        bind = binds.get(eid) if signed else None
        settled = _check_existing(
            eid, key, text_sha, start_arg, existing, actions_file, bstate, now, course, finish,
            bind is not None and matches_binding(env, bind),
        )
        if settled is not None:
            return settled
    elif too_old:
        return finish("refused", why="this idea is older than %d days: say it again if it was never filed"
                      % (ROOM_IDEA_AGE // 86400), road="room")
    bstate_tries = int((bstate.get("receipts", {}).get(eid) or {}).get("tries") or 0)
    # one kept because the shared board gave no claim was never tried (a record counts from 1)
    proof_tries = int(existing.get("tries") or 0) if isinstance(existing, dict) and existing.get("state") != UNCLAIMED else 0
    prev_tries = max(bstate_tries, proof_tries)
    road, tok_ok, cap_meta, post_bound = _resolve_road(
        eid, env, signed, binds, existing, actions_file, text_sha, start_arg, prev_tries, now, unatt,
    )
    if road is None:
        return False
    if deadline is not None:
        remaining = float(deadline) - time.time()
        if remaining < DROP_MIN_BUDGET:
            if tok_ok and post_bound:
                return finish("not drained", why="not run: too little drain time left; send it again, or it files "
                              "later without token capture proof", road=road, tries=prev_tries or None, drain=False)
            return False
        bound = min(DROP_TIMEOUT, remaining)
    else:
        bound = DROP_TIMEOUT
    tries_now = prev_tries + 1
    if not _save_unfiled_unlocked(
        actions_file, store, eid, "dropping", "board (signed)" if tok_ok else road, road, tok_ok,
        cap_meta, now, start_arg, text_sha, "kept", tries_now, publisher_claim,
    ):
        return finish("refused", why="not run: the capture record could not be saved", road=road)
    start_sent, passed = _start_as_sent(start_arg, sent, now) if start_arg else _word_as_sent(text, sent, time.time())
    out, err, retryable = _run_drop(text, road, start=start_sent, timeout=bound)
    drop_info = _read_dropped_file(out["path"]) if out else (None, None, None)
    if out and drop_info[0] is None:
        out, err, retryable = None, DROP_UNKNOWN, False
    if err == DROP_UNKNOWN:   # the `dropping` record stays, so no later drain drops it again
        return finish("kept", detail=DROP_UNKNOWN, road=road, tries=tries_now)
    if not out:
        return _settle_failed(
            actions_file, store, eid, road, tok_ok, signed, cap_meta, now, start_arg, text_sha,
            prev_tries, err, retryable, finish, publisher_claim,
        )
    drop_source = str(out["source"])
    drop_start = out.get("start") if isinstance(out.get("start"), str) else None
    proven = bool(tok_ok and drop_source == "board" and not unatt and _valid_cap_meta(cap_meta, text_sha, start_arg))
    state, detail, held, _ = classify_capture(text, drop_source, drop_start or start_arg, proven)
    if passed and state != "yours":
        state, detail = "kept", "filed in Sparks; its start time has passed, so it only asks — nothing started"
    drop_file, file_sha, path_sha = drop_info
    try:
        _save_proof_unlocked(actions_file, store, eid, lambda k: _make_proof_record(
            eid=eid, status="filed", road="board (signed)" if proven else ("room" if not signed else road),
            source=drop_source, token_verified=proven, cap_meta=cap_meta if proven else {},
            now=now, start=drop_start if start_arg else None, text_sha256=text_sha,   # as sent: a replay is matched on it
            file_sha256=file_sha, drop_file=drop_file, drop_path_sha256=path_sha,
            held=held, state=state, key=k, tries=tries_now, publisher_claim=publisher_claim,
        ))
    except (OSError, durable.Unread) as exc:
        return finish("yours" if state == "yours" else "kept", road=drop_source, owner_steps=held,
                      detail="filed in Sparks; capture proof not saved (%s), so it only asks" % _err_word(exc))
    return finish(state, detail=detail, road=drop_source, owner_steps=held)


def _idea_words(env: Dict[str, Any]) -> Optional[Tuple[str, Optional[str]]]:
    """`(text_sha256, start)` of an idea envelope, or None where drain_idea refuses its words."""
    text, text_err = _validate_text(env.get("text"))
    start_arg, start_err = _validate_start(env.get("start"))
    return None if text_err or text is None or start_err else (_text_sha256(text), start_arg)


def waits(env: Dict[str, Any], bstate: Dict[str, Any], now: float, signed: bool, root_p: Path,
          verified: Optional[Iterable[str]], actions_file: Path) -> bool:
    """True where drain_idea would only defer this idea, asked before a shared board's claim is written for it."""
    import board_publish
    if not signed:
        return not board_publish.own_pin(root_p)
    words = _idea_words(env)
    if words is None:
        return False   # drain_idea says why it is refused
    eid = str(env.get("id") or "").strip()
    existing = None
    try:
        existing = (load_proofs(actions_file).get("proofs") or {}).get(eid)
    except (OSError, durable.Unread):
        return False
    if isinstance(existing, dict) and existing.get("status") != "pending":
        return False
    tries = int((bstate.get("receipts", {}).get(eid) or {}).get("tries") or 0)
    if isinstance(existing, dict) and existing.get("state") != UNCLAIMED:
        tries = max(tries, int(existing.get("tries") or 0))
    return _resolve_road(eid, env, signed, parse_verified_bindings(verified), existing, actions_file,
                         words[0], words[1], tries, now, unattended_marker())[0] is None


def keep_unclaimed(env: Dict[str, Any], bstate: Dict[str, Any], now: float,
                   verified: Optional[Iterable[str]], actions_file: Path) -> None:
    """A POST's idea whose claim on the shared board could not be made: keep its capture proof for a later drain, and
    say so on its receipt. Nothing is filed, and an envelope that is not this POST's is left as it is."""
    eid, words = str(env.get("id") or "").strip(), _idea_words(env)
    bind, cap = parse_verified_bindings(verified).get(eid), env.get("capture_proof")
    if (words is None or bind is None or not matches_binding(env, bind) or not _valid_cap_meta(cap, *words)
            or unattended_marker()):
        return
    saved = False
    try:
        with _proofs_locked(actions_file):
            store = load_proofs(actions_file)
            existing = store["proofs"].get(eid)
            if isinstance(existing, dict) and existing.get("status") != "pending":
                return
            if (isinstance(existing, dict) and existing.get("id") == eid and existing.get("state") == "retry"
                    and verify_proof(existing, actions_file)):
                if matches_proof(env, existing):
                    return

                def corrected(k: bytes) -> Dict[str, Any]:
                    rec = dict(existing, superseding={field: cap[field] for field in CAPTURE_FIELDS})
                    rec["mac"] = _proof_mac(rec, k)
                    return rec

                _save_proof_unlocked(actions_file, store, eid, corrected)
                saved = True   # keep both the edited POST's binding and the original claim's proved-unfiled outcome
            else:
                saved = _save_unfiled_unlocked(actions_file, store, eid, "pending", "board (signed)", "board", True,
                                               dict(cap or {}), now, words[1], words[0], UNCLAIMED, 1)
    except (OSError, durable.Unread) as exc:
        print("helm: unclaimed idea proof not saved (%s)" % type(exc).__name__, file=sys.stderr)
    bstate["receipts"][eid] = idea_receipt(
        eid, "not drained", key=_clean_key(env.get("key")), road="board", at=now, steps=["sent"],
        why="not filed yet: the shared board did not confirm it; " + (
            "the next pass tries again" if saved else "send it again, or it files later without token capture proof"))


def drain_idea(
    env: Dict[str, Any],
    bstate: Dict[str, Any],
    now: float,
    signed: bool,
    root_p: Path,
    *,
    verified: Optional[Iterable[str]] = None,
    actions_file: Path,
    unattended: Optional[str] = None,
    deadline: Optional[float] = None,
    room_time: Optional[float] = None,
    publisher_claim: Optional[str] = None,
) -> bool:
    """Drain one `kind == "idea"` envelope from `act_drain`. Returns True when handled, False when deferred.

    `room_time` is the room's own time of a room event: each host reads the room from its first event with its own
    drained ids, so an old idea this host has no record of may have been filed by the host that deployed before."""
    eid = str(env.get("id") or "").strip()
    key = _clean_key(env.get("key"))
    course = _course_url(root_p)

    def finish(state: str, *, why: Optional[str] = None, detail: Optional[str] = None,
               road: Optional[str] = None, owner_steps: Sequence[str] = (), tries: Optional[int] = None,
               drain: bool = True) -> bool:
        bstate["receipts"][eid] = idea_receipt(
            eid, state, key=key, why=why, detail=detail, road=road,
            owner_steps=owner_steps, course=course, at=now, tries=tries,
            steps=["sent"] if state == "not drained" else None,
        )
        if drain:
            bstate["drained"][eid] = now
        return True

    import board_publish
    if not signed and not board_publish.own_pin(root_p):
        return False
    text, text_err = _validate_text(env.get("text"))
    if text_err or text is None:
        return finish("refused", why=text_err or "invalid idea text")
    start_arg, start_err = _validate_start(env.get("start"))
    if start_err:
        return finish("refused", why=start_err)
    text_sha = _text_sha256(text)
    binds = parse_verified_bindings(verified)
    unatt = unattended if unattended is not None else unattended_marker()
    try:
        with _proofs_locked(actions_file):
            return _drain_locked(
                eid, key, text, text_sha, start_arg, env, bstate, now, signed,
                course, binds, actions_file, unatt, deadline, finish,
                not signed and room_time is not None and now - room_time > ROOM_IDEA_AGE,
                env.get("received_at") if signed else room_time, publisher_claim,
            )
    except OSError as exc:
        return finish("refused", why="idea proof lock unavailable (%s)" % type(exc).__name__)


def wav_error(data: bytes) -> Optional[str]:
    """Why DATA is not a recording as the board's page writes it (one 16-bit mono PCM chunk, whole), or None."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:16] != b"WAVEfmt " or data[36:40] != b"data":
        return "not a WAV recording"
    size, fmt_len, codec, channels, rate, per_s, block, bits, n = struct.unpack("<I8xIHHIIHH4xI", data[4:44])
    if (fmt_len, codec, channels, block, bits, per_s) != (16, 1, 1, 2, 16, rate * 2) or not 8000 <= rate <= 48000:
        return "not a 16-bit mono WAV recording"
    if size != len(data) - 8 or n != len(data) - 44 or n % 2:
        return "the WAV recording is cut or torn"
    return None if n else "the recording is empty"


def sweep_recordings(older: float = 2 * DROP_TIMEOUT) -> int:
    """Remove this login's recordings a server that was ended in the middle of a drop left in the temp folder."""
    gone = 0
    for p in Path(tempfile.gettempdir()).glob(RECORDING_PREFIX + "*.wav"):
        try:
            st = p.lstat()
            if st.st_uid == os.getuid() and time.time() - st.st_mtime >= older:
                p.unlink()
                gone += 1
        except OSError as exc:
            print("helm: a left recording was not removed (%s)" % type(exc).__name__, file=sys.stderr)
    return gone


def file_recording(eid: str, data: bytes, token: str, origin: str, actions_file: Path, root_p: Path,
                   said: Optional[int] = None) -> Dict[str, Any]:
    """File one recording the server verified (Origin, token, size, `wav_error`): its receipt. An id is good for one drop:
    sent again after a lost answer it reads what became of the first. `said`, the page's word for when it was recorded,
    becomes the dropped file's time, which Sparks dates the note and a spoken start by, as its own roads set it."""
    now, sha, course = time.time(), hashlib.sha256(data).hexdigest(), _course_url(root_p)
    key, unatt = _clean_key("idea:" + eid), unattended_marker()
    road, ok = ("unattended", False) if unatt else (AUDIO_ROAD, True)
    meta = {"origin": origin, "received_at": now, "token_digest": hashlib.sha256(b"\0".join(
        v.encode("utf-8", "replace") for v in ("helm-idea-audio", token, eid, origin, sha))).hexdigest()}

    def answer(state: str, road: str = "board", **words: Any) -> Dict[str, Any]:
        return idea_receipt(eid, state, key=key, course=course, steps=["sent", state], road=road, **words)

    try:
        with tempfile.NamedTemporaryFile(prefix=RECORDING_PREFIX, suffix=".wav") as fh, _proofs_locked(actions_file):   # mode 0600
            fh.write(data)
            fh.flush()
            try:
                store = load_proofs(actions_file)
            except (OSError, durable.Unread) as exc:
                return answer("refused", why="idea proof store unreadable (%s)" % _err_word(exc))
            old = store["proofs"].get(eid)
            if old is not None:
                if not verify_proof(old, actions_file) or old["id"] != eid or old["text_sha256"] != sha:
                    return answer("refused", why="this idea's id was used before for something else")
                if old["status"] == "refused":
                    return answer("refused", why="this recording was refused before: send it as a new idea")
                return answer("kept", old["source"], detail=AUDIO_FILED if old["status"] == "filed" else DROP_UNKNOWN)
            if not _save_unfiled_unlocked(actions_file, store, eid, "dropping", road, "board", ok, meta, now, None, sha, "kept", 1):
                return answer("refused", why="not run: the capture record could not be saved")
            out, err, _ = _run_drop(None, "board", audio=fh.name)
            drop_file, file_sha, path_sha = _read_dropped_file(out["path"]) if out else (None, None, None)
            if err == DROP_UNKNOWN or (out and file_sha != sha):
                return answer("kept", detail=DROP_UNKNOWN)
            if not out:
                _save_unfiled_unlocked(actions_file, store, eid, "refused", road, "board", ok, meta, now, None, sha, "refused", 1)
                return answer("refused", why=err or "sparks drop failed")
            if said is not None and 0 <= now - said <= ROOM_IDEA_AGE:
                try:
                    os.utime(out["path"], (said, said))
                except OSError as exc:   # Sparks may have taken it already: the drop's own time stands
                    print("helm: a recording keeps the time it was filed (%s)" % type(exc).__name__, file=sys.stderr)
            source = str(out["source"])
            proven = ok and source == "board"
            try:
                _save_proof_unlocked(actions_file, store, eid, lambda k: _make_proof_record(
                    eid=eid, status="filed", road=AUDIO_ROAD if proven else source, source=source, token_verified=proven,
                    cap_meta=meta if proven else {}, now=now, start=None, text_sha256=sha, file_sha256=file_sha,
                    drop_file=drop_file, drop_path_sha256=path_sha, held=(), state="kept", key=k))
            except (OSError, durable.Unread) as exc:
                return answer("kept", source, detail="filed in Sparks as a recording; capture proof not saved (%s), so it only asks" % _err_word(exc))
            return answer("kept", source, detail=AUDIO_FILED)
    except OSError as exc:
        return answer("refused", why="the recording could not be kept here (%s)" % type(exc).__name__)


def _pass_over(body: BinaryIO, n: int) -> None:
    """Read what was sent, up to the cap: where a server closes on unread bytes, the browser loses the answer."""
    left = min(n, IDEA_AUDIO_MAX)
    while left > 0:
        got = len(body.read(min(left, 1 << 16)))
        left = left - got if got else 0


def receive_recording(
    headers: Mapping[str, str],
    body: BinaryIO,
    token: str,
    origins: Collection[str],
    actions_file: Path,
    root_p: Path,
) -> Tuple[int, str, str]:
    """`POST /idea-audio`: `(status, answer, its type)` for one raw WAV with its idea's id in a header, the Origin and the token as
    an action's. No drain and no log line: `sparks drop --audio` files it at once."""
    def say(code: int, **got: Any) -> Tuple[int, str, str]:
        return code, json.dumps(dict(got, ok=code == 200), ensure_ascii=False), "application/json"

    def no(code: int, why: str) -> Tuple[int, str, str]:
        return say(code, error=why)

    origin = (headers.get("Origin") or "").rstrip("/")
    if origin not in origins:
        return no(403, "refused: invalid Origin")
    size = str(headers.get("Content-Length") or "").strip()
    if not re.fullmatch(r"[0-9]{1,15}", size):
        return no(411, "the recording came with no length")
    n, given = int(size), str(headers.get("X-Helm-Token") or "")
    try:
        if not (given and hmac.compare_digest(given.encode("utf-8", "replace"), token.encode("utf-8"))):
            _pass_over(body, n)
            return no(403, "refused: invalid or missing helm token")
        if n > IDEA_AUDIO_MAX:
            _pass_over(body, n)
            return no(413, "the recording is too large: %d MB is the most" % (IDEA_AUDIO_MAX // 1000000))
        data = body.read(n)
    except OSError:
        return no(400, "the recording did not arrive whole")
    if len(data) != n:
        return no(400, "the recording did not arrive whole")
    eid = str(headers.get("X-Idea-Id") or "")
    if not board_input.EVENT_ID_RE.fullmatch(eid):
        return no(400, "missing or invalid idea id")
    why = wav_error(data)
    if why:
        return no(415, why)
    at = str(headers.get("X-Idea-At") or "")
    said = int(at) if re.fullmatch(r"[0-9]{1,12}", at) else None
    return say(200, receipts={eid: file_recording(eid, data, token, origin, actions_file, root_p, said)})


def parse_editor_act(raw: bytes) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """`(act, None)` for the closed JSON object the extension's `regatta.idea` writes, else `(None, why)`."""
    if len(raw) > EDITOR_ACT_BYTES:
        return None, "editor act is too large"
    try:
        act = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return None, "editor act is not JSON"
    if not isinstance(act, dict) or set(act) != EDITOR_ACT_FIELDS:
        return None, "editor act has other fields than this helm reads"
    if type(act["version"]) is not int or act["version"] != EDITOR_ACT_VERSION:
        return None, "editor act has a version this helm does not read"
    if not isinstance(act["id"], str) or not EDITOR_ID_RE.fullmatch(act["id"]):
        return None, "editor act has an invalid id"
    at_ok = type(act["at"]) in (int, float) and 0 < act["at"] < 1e12   # NaN and an integer past a float fail it too
    if not at_ok or type(act["focused"]) is not bool or type(act["remote"]) is not bool:
        return None, "editor act has an invalid field"
    return act, None


def editor_unproven(act: Dict[str, Any], now: float, unattended: Optional[str]) -> Optional[str]:
    """Why ACT is no attended evidence, or None. Such an act still files: its start word only asks."""
    if unattended:
        return "an unattended caller"
    try:
        mark = helmlib._common().agent_mark()   # an agent's shell is no editor's
    except (ImportError, AttributeError):
        return "a regatta core that names no agents' marks"
    if mark:
        return "an agent's shell (%s)" % mark
    if act["remote"]:
        return "a remote window"
    if not act["focused"]:
        return "a window without focus"
    if not -1.0 <= now - act["at"] <= EDITOR_ACT_FRESH:
        return "an act not of this moment"
    return None


def file_editor_act(
    act: Dict[str, Any],
    text: str,
    actions_file: Path,
    *,
    config: Optional[str] = None,
    course: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    """File one editor act and store its proof: `(receipt, exit code)`. An act's id is good for one drop, whatever came of it."""
    now = time.time()
    unatt = unattended_marker()
    unproven = editor_unproven(act, now, unatt)
    if unproven:
        print("helm idea: no attended editor evidence (%s), so a start word only asks" % unproven, file=sys.stderr)
    eid, text_sha = act["id"], _text_sha256(text)

    def refused(why: str, rc: int = 2) -> Tuple[Dict[str, Any], int]:
        return idea_receipt(None, "refused", why=why, road="editor", course=course), rc

    try:
        with _proofs_locked(actions_file):
            try:
                store = load_proofs(actions_file)
            except (OSError, durable.Unread) as exc:
                return refused("idea proof store unreadable (%s)" % _err_word(exc))
            if eid in store["proofs"]:
                return refused("this editor act was used before")
            if not _save_unfiled_unlocked(actions_file, store, eid, "dropping", "editor", "editor", False,
                                          {}, now, None, text_sha, "kept", 1):
                return refused("not run: the capture record could not be saved")
            clock = time.time()
            sent = act["at"] if act["at"] <= clock else None   # however long the lock took: the words mean that moment
            start, passed = _word_as_sent(text, sent, clock)
            out, err, retryable = _run_drop(text, "editor", start=start, config=config)
            drop_file, file_sha, path_sha = _read_dropped_file(out["path"]) if out else (None, None, None)
            if err == DROP_UNKNOWN or (out and drop_file is None):
                return idea_receipt(None, "kept", detail=DROP_UNKNOWN, road="editor", course=course), 0
            if not out:
                _save_unfiled_unlocked(actions_file, store, eid, "refused", "editor", "editor", False,
                                       {}, now, None, text_sha, "refused", 1)
                return refused(err or "sparks drop failed", 1 if retryable else 2)
            source = str(out["source"])
            proven = not unproven and source == "editor"
            drop_start = out.get("start") if isinstance(out.get("start"), str) else None
            state, detail, held, heard = classify_capture(text, source, drop_start, proven)
            if heard and unproven and source == "editor" and state == "kept":
                detail = "filed in Sparks; its start word only asks (%s) — nothing started" % unproven
            if passed and state != "yours":
                state, detail = "kept", "filed in Sparks; its start time has passed, so it only asks — nothing started"
            try:
                _save_proof_unlocked(actions_file, store, eid, lambda k: _make_proof_record(
                    eid=eid, status="filed", road=EDITOR_ROAD if proven else "editor", source=source,
                    token_verified=False, cap_meta={"received_at": act["at"]}, now=now, start=None,
                    text_sha256=text_sha, file_sha256=file_sha, drop_file=drop_file, drop_path_sha256=path_sha,
                    held=held, state=state, key=k,
                ))
            except (OSError, durable.Unread) as exc:
                state = "yours" if state == "yours" else "kept"
                detail = "filed in Sparks; capture proof not saved (%s), so it only asks" % _err_word(exc)
            return idea_receipt(None, state, detail=detail, road=source, owner_steps=held, course=course), 0
    except OSError as exc:
        return refused("idea proof lock unavailable (%s)" % type(exc).__name__)


def cli_idea(args: Any) -> int:
    """`regatta helm idea "<text>" [--start WHEN] [--source cli|editor] [--config PATH] [--dry-run] [--json]`,
    or `regatta helm idea --editor-act [--config PATH] [--dry-run] [--json]` with the act on stdin."""
    as_json = bool(getattr(args, "json", False))
    dry_run = bool(getattr(args, "dry_run", False))
    course = _course_url()

    def emit(rcpt: Dict[str, Any], rc: int) -> int:
        if as_json:
            print(json.dumps(rcpt, ensure_ascii=False, sort_keys=True))
        else:
            msg = rcpt.get("why") or rcpt.get("detail") or rcpt["state"]
            stream = sys.stderr if rcpt["state"] == "refused" else sys.stdout
            print("%s: %s" % (rcpt["state"], msg), file=stream)
            if rcpt.get("course") and rcpt["state"] != "refused":
                print("course: %s" % rcpt["course"])
        return rc

    raw_text = getattr(args, "text", None)
    raw_source = getattr(args, "source", None)
    act: Optional[Dict[str, Any]] = None
    if getattr(args, "editor_act", False):
        act_err: Optional[str] = "--editor-act takes the act on stdin, with no text, --start or --source"
        if raw_text is None and raw_source is None and getattr(args, "start", None) is None:
            act, act_err = parse_editor_act(sys.stdin.buffer.read(EDITOR_ACT_BYTES + 1))
        if act is None:
            return emit(idea_receipt(None, "refused", why=act_err, course=course, dry_run=dry_run), 2)
        raw_text, raw_source = act["text"], "editor"
    elif raw_text == "-" or (raw_text is None and not sys.stdin.isatty()):
        try:
            raw_text = sys.stdin.read()
        except UnicodeDecodeError:
            return emit(idea_receipt(None, "refused", why="stdin is not valid UTF-8", course=course, dry_run=dry_run), 2)
    text, text_err = _validate_text(raw_text)
    if text_err or text is None:
        return emit(idea_receipt(None, "refused", why=text_err or "idea text is empty", course=course, dry_run=dry_run), 2)
    start_arg, start_err = _validate_start(getattr(args, "start", None))
    if start_err:
        return emit(idea_receipt(None, "refused", why=start_err, course=course, dry_run=dry_run), 2)
    raw_config = getattr(args, "config", None)
    if raw_config is not None and (not isinstance(raw_config, str) or not raw_config.strip() or "\0" in raw_config):
        return emit(idea_receipt(None, "refused", why="invalid --config path", course=course, dry_run=dry_run), 2)
    road = "cli" if raw_source is None else str(raw_source).strip().lower()
    if road not in CLI_ROADS:
        return emit(idea_receipt(
            None, "refused",
            why="invalid --source %r (use cli or editor)" % (raw_source or ""),
            course=course, dry_run=dry_run,
        ), 2)
    if act is not None and not dry_run:
        import helm_render   # it imports this module
        return emit(*file_editor_act(act, text, helm_render.state_actions_file(), config=raw_config, course=course))
    out, err, retryable = _run_drop(
        text, road, start=start_arg, config=raw_config, dry_run=dry_run,
    )
    if err == DROP_UNKNOWN:
        return emit(idea_receipt(None, "kept", detail=DROP_UNKNOWN, road=road, course=course), 0)
    if not out:
        return emit(idea_receipt(
            None, "refused", why=err or "sparks drop failed", road=road, course=course, dry_run=dry_run,
        ), 1 if retryable else 2)
    drop_source = str(out["source"])
    drop_start = out.get("start") if isinstance(out.get("start"), str) else None
    # Neither `cli` (rejected by backlog_ideas.start_state) nor the bare label `editor` is a proven own
    # capture: both settle to `kept` or `yours`, never `queued` (only file_editor_act's evidence is one).
    # Only a dry run brings an act here. Its preview judges the words and the evidence, not the proof
    # store, an id used before or a start time that has passed: file_editor_act alone reads those.
    attended = act is not None and drop_source == "editor" and not editor_unproven(act, time.time(), unattended_marker())
    state, detail, held, _ = classify_capture(text, drop_source, drop_start or start_arg, attended)
    if dry_run:
        detail = "dry-run: " + detail
    return emit(idea_receipt(
        None, state, detail=detail, road=drop_source, owner_steps=held, course=course, dry_run=dry_run,
    ), 0)
