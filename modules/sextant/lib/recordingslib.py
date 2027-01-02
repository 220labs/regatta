"""Ended-meetings reader and ownership planner for `navigate recordings` (S1).

Reads ended timed calendar events, applies navigator's narrowed ownership rule
(organization `domains:`, `people:` and `scope:`, the owner's own list, and
remembered `recordings whose` answers), reports confidential scopes lacking a
profile, computes per-source-calendar survey counts, and writes one mode-0600
state row per opaque meeting id.

Privacy (R17, R20): no meeting title, description, attachment title, guest
name, or guest's email address is written to state rows, logs, or stdout/stderr.
The survey lines name each source calendar by its id, the owner's own address.
Platform-neutral (R23): reads only standard Calendar event fields.
Stdlib only, Python 3.9 compatible.
"""
import contextlib
import datetime
import fcntl
import hashlib
import html
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple, Union

OPAQUE_ID_RE = re.compile(r"^rec-[0-9a-f]{16}$")
EMAIL_RE = re.compile(r"^[^@\s<>]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$")
SCOPE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
NOT_INVITES = ("workingLocation", "outOfOffice", "focusTime", "birthday", "fromGmail")
NO_NETWORK = ("", "own", "none", "no", "false", "-", "null", "~")
DEFAULT_DAYS = 3
MAX_DAYS = 366
LOCK_WAIT_S = 30.0
OWN_LIST_KEY = "sextant/recordings-own"
# What a printed row may hold: no file id, and no key a later step stored (R17).
PRINTED = ("id", "kind", "start", "end", "conference", "recorded", "owner", "owner_by", "ask_reasons", "counts",
           "first_seen", "updated", "answered")


class StateBusy(Exception):
    """Another recordings run held the state lock for longer than this one waits."""


def config_dir() -> Path:
    return Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()


def default_state_dir() -> Path:
    raw = os.environ.get("NAVIGATE_RECORDINGS_STATE")
    return Path(raw).expanduser() if raw else Path.home() / ".local" / "state" / "navigate" / "recordings"


def default_log_path() -> Path:
    raw = os.environ.get("NAVIGATE_RECORDINGS_LOG")
    return Path(raw).expanduser() if raw else Path.home() / "Library" / "Logs" / "navigate" / "recordings.log"


def normalize_addr(raw: Any) -> str:
    """Extract and lowercase an email address, or '' when absent."""
    if not isinstance(raw, str):
        return ""
    m = re.search(r"<([^>\s]+)>", raw)
    s = (m.group(1) if m else raw).strip().strip("<>").lower()
    return s if "@" in s else ""


# A block tag while `html_text` works: \x00, or for one that says whose the next text is its own pair, \x01-\x06 open and
# \x11-\x16 closed. A `dt` holds no name, so its opening counts for nothing.
_FIELD_TAGS = ("td", "th", "dd", "ul", "ol", "dt")
_BLOCK = "[\x00-\x06\x11-\x16]"


def _block_token(m: "re.Match[str]") -> str:
    name = m.group(2).lower()
    return chr((0x11 if m.group(1) else 0x01) + _FIELD_TAGS.index(name)) if name in _FIELD_TAGS else "\x00"


def _join_name(m: "re.Match[str]") -> str:
    """A bare mark joined to the text after its blocks, or left as it stands where a field opened after it closes empty."""
    opened: List[str] = []
    empty_list = False
    for c in m.group(2):
        if "\x01" <= c <= "\x05":
            opened.append(c)
        elif "\x11" <= c <= "\x16" and chr(ord(c) - 0x10) in opened:
            while opened.pop() != chr(ord(c) - 0x10):
                pass
            if not opened and c <= "\x13":
                return m.group(0)
            empty_list = empty_list or not opened
        elif "\x11" <= c <= "\x13" or c == "\x16":   # the mark's own cell closes, any empty list in it too: the next is the name's
            empty_list = False
    return m.group(0) if empty_list else m.group(1) + " "


def html_text(s: Optional[str]) -> str:
    """The invite's text for the `network:` read: a block starts a line of its own, bar one opened right after a bare
    mark, which holds its name."""
    t = re.sub(r"(?i)<[bh]r(?=[\s/>])[^>]*>|</(?:p|div|li|h\d)>", "\n", re.sub(_BLOCK, "", s or ""))
    t = re.sub(r"(?i)<(/?)(p|div|ul|ol|li|h\d|tr|td|th|table|blockquote|pre|section|article|header|footer|dl|dt|dd)"
               r"(?=[\s/>])[^>]*>", _block_token, t)
    t = html.unescape(re.sub(r"<[^>]*>", "", t))
    # `network:<ul><li>Quarry`: the blocks between a mark with no name and the text after them join the two, but never past
    # an empty cell, `dd` or list, whose next text is another field's
    t = re.sub(rf"(?im)((?:^|(?<={_BLOCK}))[^\S\n]*(?:[-*+>][^\S\n]*)*[`*_]*network[`*_]*[^\S\n]*:[`*_]*[^\S\n]*)"
               rf"({_BLOCK}(?:{_BLOCK}|[^\S\n])*)", _join_name, t)
    return re.sub(_BLOCK, "\n", t)


def parse_rfc3339(s: str) -> datetime.datetime:
    """Parse RFC 3339 timestamp safely on Python 3.9+ (handles Z/z and any fractional digit count)."""
    fixed = re.sub(r"(?<=^\d{4}-\d{2}-\d{2})t", "T", s.strip())
    fixed = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), fixed)
    fixed = re.sub(r"[Zz]$", "+00:00", fixed)
    dt = datetime.datetime.fromisoformat(fixed)
    if dt.tzinfo is None:
        raise ValueError("timestamp has no timezone")
    return dt


def rfc3339(dt: datetime.datetime) -> str:
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _instant(t: Any) -> Optional[Tuple[str, str]]:
    if not isinstance(t, dict):
        return None
    if t.get("date"):
        return ("date", str(t["date"]))
    if t.get("dateTime"):
        try:
            dt = parse_rfc3339(str(t["dateTime"])).astimezone(datetime.timezone.utc)
            return ("at", dt.strftime("%Y%m%dT%H%M%SZ"))
        except ValueError:
            return ("raw", str(t["dateTime"]))
    return None


def invite_key(ev: Dict[str, Any]) -> Tuple[str, str]:
    """(iCalUID or id, originalStartTime UTC or ''), matching navigate companions."""
    at = _instant(ev.get("originalStartTime"))
    uid = str(ev.get("iCalUID") or ev.get("id") or "")
    return (uid, at[1] if at else "")


def opaque_id(key: Tuple[str, str]) -> str:
    raw = (key[0] + "\x00" + key[1]).encode("utf-8")
    return "rec-" + hashlib.sha256(raw).hexdigest()[:16]


def network_of(text: str) -> Optional[str]:
    """Detect an expert network marker (`network: <name>`) anywhere in invite text."""
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"\s*(?:[-*+>]\s*)*[`*_]*network[`*_]*\s*:[`*_]*\s*(.*?)\s*$", line, re.I)
        if not m:
            continue
        value = m.group(1)
        if not value.strip("`*_ \"'"):
            items = []
            for nxt in lines[i + 1:]:
                li = re.match(r"\s*-\s+(.*?)\s*$", nxt)
                if not li:
                    break
                items.append(li.group(1))
            value = ", ".join(items)
        names = [v.strip("`*_ \"'") for v in value.strip("`*_ \"'[]").split(",")]
        names = [n for n in names if n.lower() not in NO_NETWORK]
        if names:
            return ", ".join(names)
    return None


def has_conference_link(ev: Dict[str, Any]) -> bool:
    """True when the Calendar event carries a conference link or conference entry point."""
    if isinstance(ev.get("hangoutLink"), str) and ev["hangoutLink"].strip():
        return True
    cd = ev.get("conferenceData")
    if isinstance(cd, dict):
        if isinstance(cd.get("conferenceId"), str) and cd["conferenceId"].strip():
            return True
        for ep in cd.get("entryPoints") or ():
            if isinstance(ep, dict) and isinstance(ep.get("uri"), str) and ep["uri"].strip():
                return True
    return False


def event_attachments(ev: Dict[str, Any]) -> List[Dict[str, str]]:
    """Recording and notes attachments that carry a Drive fileId (ids and closed kind only)."""
    seen: Set[str] = set()
    out: List[Dict[str, str]] = []
    for att in ev.get("attachments") or ():
        if not isinstance(att, dict):
            continue
        fid = att.get("fileId")
        if not isinstance(fid, str) or not fid.strip():
            continue
        fid = fid.strip()
        mime = (att.get("mimeType") or "").strip().lower() if isinstance(att.get("mimeType"), str) else ""
        if mime.startswith("video/") or mime.startswith("audio/"):
            kind = "recording"
        elif mime == "application/vnd.google-apps.document":
            kind = "notes"
        else:
            continue
        if fid not in seen:
            seen.add(fid)
            out.append({"file_id": fid, "kind": kind})
    out.sort(key=lambda a: (a["kind"], a["file_id"]))
    return out


def orgs_for(addresses: Iterable[str], orgs: Sequence[Dict[str, Any]]) -> List[str]:
    """Organization profile names matching any address by domain/subdomain or `people:`."""
    clean = [a for a in (normalize_addr(x) for x in addresses) if a]
    hosts = {a.rsplit("@", 1)[-1] for a in clean}
    addrs = set(clean)
    matched = []
    for o in orgs:
        domains = o.get("domains") or ()
        people = o.get("people") or ()
        if any(h == d or h.endswith("." + d) for h in hosts for d in domains) or any(p in addrs for p in people):
            matched.append(o["name"])
    return sorted(set(matched))


def read_own_list(path: Optional[Path] = None) -> Tuple[Set[str], Optional[str]]:
    """Read the owner's own address list (`sextant/recordings-own`).

    Absent -> (empty set, None), which fails closed for any outside guest.
    Present (or dangling link) and unreadable or malformed -> (empty set, error).
    """
    if path is None:
        raw = os.environ.get("NAVIGATE_RECORDINGS_OWN")
        p = Path(raw).expanduser() if raw else config_dir() / OWN_LIST_KEY
    else:
        p = Path(path).expanduser()
    try:
        os.lstat(p)
    except (FileNotFoundError, NotADirectoryError):
        return set(), None
    except OSError as e:
        return set(), f"own list {p} cannot be read: {e.strerror or type(e).__name__}"
    try:
        text = p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        return set(), f"own list {p} cannot be read: {e}"
    addrs: Set[str] = set()
    for line in text.splitlines():
        body = re.sub(r"(^|\s)#.*$", "", line).strip()
        if not body:
            continue
        for part in re.split(r"[,;\s]+", body):
            tok = part.strip()
            if not tok:
                continue
            addr = normalize_addr(tok)
            if not addr or not EMAIL_RE.match(addr):
                return set(), f"own list {p} holds an invalid address"
            addrs.add(addr)
    return addrs, None


def read_scope_registry(common_mod: Any, path: Optional[Path] = None) -> Tuple[List[str], bool]:
    """(sorted confidential scope names, torn_or_unreadable). Fails closed if core or registry fails.

    A registry that is absent is no confidential scope only where none was meant: no path named, no overlay installed.
    """
    if common_mod is None:
        return [], True
    env_p = os.environ.get("CLAUDE_REPOS_JSON")
    if path is None:
        p = Path(env_p).expanduser() if env_p else config_dir() / "wharf" / "repos.json"
    else:
        p = Path(path).expanduser()
    reg, torn = common_mod.read_registry(p)
    if torn:
        return [], True
    if not isinstance(reg, dict):
        return [], bool(path or env_p or common_mod.overlay_installed(dangling_too=True))
    return sorted(common_mod.confidential_scopes(reg=reg).keys()), False


def _ensure_dir_0700(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)


@contextlib.contextmanager
def _locked(state_dir: Path) -> Iterator[None]:
    """One plan or `whose` at a time, from profile and Calendar collection through ownership and row writes."""
    _ensure_dir_0700(state_dir)
    fd = os.open(str(state_dir / ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        until = time.monotonic() + LOCK_WAIT_S
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= until:
                    raise StateBusy(f"another recordings run has held the state for {LOCK_WAIT_S:g} s: "
                                    "see whether it is stuck, then run this again") from None
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)


def write_json_0600(path: Path, obj: Any) -> None:
    """Atomically write JSON with mode 0600 regardless of umask."""
    _ensure_dir_0700(path.parent)
    tmp = path.parent / f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    raw = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    wrote = False
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp), str(path))
        os.chmod(path, 0o600)
        wrote = True
    finally:
        if not wrote:
            with contextlib.suppress(OSError):
                os.unlink(str(tmp))


def append_log_0600(log_path: Optional[Path], line: str) -> None:
    """Append one counts-only line to recordings.log (mode 0600)."""
    if log_path is None:
        return
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(log_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.fchmod(fd, 0o600)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(f"{stamp}\t{line}\n")
    except OSError:
        return


def read_whose(state_dir: Path) -> Tuple[Dict[str, Dict[str, str]], Optional[str]]:
    """Read remembered `whose` answers from `<state_dir>/whose.json`."""
    p = state_dir / "whose.json"
    try:
        os.lstat(p)
    except (FileNotFoundError, NotADirectoryError):
        return {}, None
    except OSError as e:
        return {}, f"whose state {p} cannot be read: {e.strerror or type(e).__name__}"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        return {}, f"whose state {p} cannot be read: {e}"
    if not isinstance(data, dict):
        return {}, f"whose state {p} is malformed"
    out: Dict[str, Dict[str, str]] = {}
    for k, v in data.items():
        if isinstance(k, str) and OPAQUE_ID_RE.match(k) and isinstance(v, dict) and isinstance(v.get("owner"), str):
            out[k] = {"owner": v["owner"], "answered": str(v.get("answered") or ""), "end": str(v.get("end") or "")}
        else:
            return {}, f"whose state {p} holds a malformed entry"
    return out, None


def _guest_facts(ev: Dict[str, Any], mine: Set[str]) -> Dict[str, Any]:
    """Whom one calendar copy names beside the owner, and what it says it leaves out."""
    org = ev.get("organizer") if isinstance(ev.get("organizer"), dict) else {}
    org_email = normalize_addr(org.get("email"))
    unidentifiable = bool(org and not org.get("self") and not org_email)
    others: List[str] = []
    extra_guests = False
    for a in ev.get("attendees") or ():
        if not isinstance(a, dict):
            continue
        ag = a.get("additionalGuests")
        if isinstance(ag, int) and not isinstance(ag, bool) and ag > 0:
            extra_guests = True
        if a.get("self") or a.get("resource"):
            continue
        addr = normalize_addr(a.get("email"))
        if not addr:
            unidentifiable = True
        elif addr not in mine and addr not in others:
            others.append(addr)
    people = list(others)
    if org_email and not org.get("self") and org_email not in mine and org_email not in people:
        people.append(org_email)
    return {
        "people": people,
        "has_other_attendee": bool(others),
        "unidentifiable_guest": unidentifiable,
        "hidden_flag": ev.get("guestsCanSeeOtherGuests") is False,
        "omitted_flag": ev.get("attendeesOmitted") is True or extra_guests,
    }


def declined(ev: Dict[str, Any]) -> bool:
    """True when this calendar's own answer to the invite is no."""
    return any(isinstance(a, dict) and a.get("self") and a.get("responseStatus") == "declined"
               for a in ev.get("attendees") or ())


def solo_block(ev: Dict[str, Any], mine: Set[str], guests: Optional[Dict[str, Any]] = None) -> bool:
    """True for the owner's own block: no conference link and nobody else on it."""
    guests = guests or _guest_facts(ev, mine)
    org = ev.get("organizer")
    alone = isinstance(org, dict) and org.get("self") and not any(v for k, v in guests.items() if k != "hidden_flag")
    # the owner's own block hides its guests from nobody
    return not has_conference_link(ev) and bool(alone or not any(guests.values()))


def _parse_ended_event(
    ev: Dict[str, Any],
    src: str,
    mine: Set[str],
    tmin: datetime.datetime,
    now: datetime.datetime,
) -> Optional[Dict[str, Any]]:
    """Extract normalized meeting facts from one Calendar event, or None if skipped."""
    if not isinstance(ev, dict) or ev.get("status") == "cancelled":
        return None
    if ev.get("eventType") in NOT_INVITES:
        return None
    st_raw = (ev.get("start") or {}).get("dateTime") if isinstance(ev.get("start"), dict) else None
    en_raw = (ev.get("end") or {}).get("dateTime") if isinstance(ev.get("end"), dict) else None
    if not isinstance(st_raw, str) or not isinstance(en_raw, str):
        return None
    try:
        start_dt = parse_rfc3339(st_raw)
        end_dt = parse_rfc3339(en_raw)
    except ValueError:
        return None
    if end_dt > now or end_dt < tmin:
        return None
    guests = _guest_facts(ev, mine)
    if declined(ev) or solo_block(ev, mine, guests):
        return None
    return {
        "key": invite_key(ev),
        "src": src,
        "start": rfc3339(start_dt),
        "end": rfc3339(end_dt),
        "conference": has_conference_link(ev),
        "attachments": event_attachments(ev),
        **guests,
    }


def _network_keys(events: Iterable[Any], network_fn: Callable[[str], Optional[str]]) -> Set[Tuple[str, str]]:
    """Keys of the invites whose text names a network, a declined or cancelled copy's mark included."""
    return {
        invite_key(ev) for ev in events
        if isinstance(ev, dict) and network_fn(str(ev.get("summary") or "") + "\n" + html_text(ev.get("description")))
    }


def _merge_copies(copies: Sequence[Dict[str, Any]], refused: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
    """Merge calendar copies sharing one invite_key into one meeting record.

    REFUSED holds the guest facts of the copies that are no meeting here (declined, cancelled, moved): a guest only
    they name still counts, and what they do not name says nothing.
    """
    told = list(copies) + list(refused)
    people: List[str] = []
    atts_by_id: Dict[str, Dict[str, str]] = {}
    for c in told:
        for addr in c["people"]:
            if addr not in people:
                people.append(addr)
    for c in copies:
        for att in c["attachments"]:
            atts_by_id.setdefault(att["file_id"], att)
    atts = sorted(atts_by_id.values(), key=lambda a: (a["kind"], a["file_id"]))
    return {
        "key": copies[0]["key"],
        "id": opaque_id(copies[0]["key"]),
        "start": copies[0]["start"],
        "end": copies[0]["end"],
        "people": people,
        "unidentifiable_guest": any(c["unidentifiable_guest"] for c in told),
        "hidden_guests": any(c["hidden_flag"] for c in told) or not any(c["has_other_attendee"] for c in copies),
        "shortened_guests": any(c["omitted_flag"] for c in told),
        "conference": any(c["conference"] for c in copies),
        "attachments": atts,
    }


def _classify_meeting(
    mt: Dict[str, Any],
    orgs: Sequence[Dict[str, Any]],
    org_errors: Sequence[Dict[str, Any]],
    own_list: Set[str],
    missing_scopes: Sequence[str],
    torn_registry: bool,
    own_list_err: Optional[str],
    whose_map: Dict[str, Dict[str, str]],
    whose_err: Optional[str],
) -> Tuple[str, str, List[str]]:
    """Return (owner, owner_by, ask_reasons) for one non-network ended meeting."""
    valid_org_names = {o["name"] for o in orgs}
    saved = whose_map.get(mt["id"]) if not whose_err else None
    if saved and saved["end"] == mt["end"]:                 # an event moved since is another meeting: the rule places it
        ans = saved["owner"]
        if ans == "own":
            return "own", "whose", []
        if not org_errors and ans in valid_org_names:
            return ans, "whose", []
        return "ask", "rule", ["bad_profile" if org_errors else "answer_names_no_profile"]
    reasons: List[str] = []
    if torn_registry:
        reasons.append("torn_registry")
    if org_errors:
        reasons.append("bad_profile")
    if own_list_err:
        reasons.append("unreadable_own_list")
    if whose_err:
        reasons.append("unreadable_whose")
    if missing_scopes:
        reasons.append("missing_scope_profile")
    if mt["hidden_guests"]:
        reasons.append("hidden_guests")
    if mt["shortened_guests"]:
        reasons.append("shortened_guests")
    matched = orgs_for(mt["people"], orgs)
    if len(matched) > 1:
        reasons.append("two_orgs")
    if mt.get("unidentifiable_guest") or any(not orgs_for([addr], orgs) and addr not in own_list for addr in mt["people"]):
        reasons.append("unplaced_guest")
    if reasons:
        return "ask", "rule", reasons
    if len(matched) == 1:
        return matched[0], "rule", []
    return "own", "rule", []


def _write_state_row(state_dir: Path, mt: Dict[str, Any], owner: str, owner_by: str, reasons: List[str], now_iso: str,
                     errors: List[str], answered: Optional[str] = None) -> Dict[str, Any]:
    """Write or update one opaque mode-0600 state row, preserving keys from later steps.

    File ids stand in the row of the owner's own meeting alone (R17). A row that does not read is set aside, never
    written over, and said in ERRORS.
    """
    row_path = state_dir / "meetings" / (mt["id"] + ".json")
    prev: Dict[str, Any] = {}
    if row_path.is_file():
        loaded: Any = None
        with contextlib.suppress(OSError, ValueError, RecursionError):
            loaded = json.loads(row_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            prev = loaded
        else:
            aside = f"{row_path.name}.unread-{secrets.token_hex(4)}"
            os.replace(row_path, row_path.with_name(aside))
            errors.append(f"state row {mt['id']} did not read: set aside as {aside}")
    rec_n = sum(1 for a in mt["attachments"] if a["kind"] == "recording")
    notes_n = sum(1 for a in mt["attachments"] if a["kind"] == "notes")
    row = dict(prev)
    row.update({
        "id": mt["id"],
        "kind": "event",
        "start": mt["start"],
        "end": mt["end"],
        "conference": mt["conference"],
        "recorded": rec_n > 0,
        "owner": owner,
        "owner_by": owner_by,
        "ask_reasons": list(reasons),
        "attachments": mt["attachments"] if owner == "own" else [],
        "counts": {"recordings": rec_n, "notes": notes_n, "attendees": len(mt["people"])},
        "first_seen": prev.get("first_seen") or now_iso,
        "updated": now_iso,
    })
    if answered:
        row["answered"] = answered
    else:
        row.pop("answered", None)
    row.pop("skip_reason", None)
    write_json_0600(row_path, row)
    return row


def _skip_unplanned(state_dir: Path, planned: Set[str], excluded: Dict[str, str],
                    tmin: datetime.datetime, now: datetime.datetime, errors: List[str]) -> None:
    """Retire saved event rows absent from this window's plan, retaining later steps' progress (D1-A)."""
    folder = state_dir / "meetings"
    try:
        paths = sorted(folder.iterdir())
    except FileNotFoundError:
        return
    for path in paths:
        rid = path.stem
        if path.suffix != ".json" or not OPAQUE_ID_RE.fullmatch(rid) or rid in planned:
            continue
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(row, dict) or row.get("kind") != "event":
                continue
            end_raw = row.get("end")
            if not isinstance(end_raw, str):
                raise ValueError("state row has no readable end")
            end = parse_rfc3339(end_raw)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            errors.append(f"state row {rid} did not read: cannot mark skipped")
            continue
        if not tmin <= end <= now:
            continue
        row.update({"owner": "skipped", "owner_by": "rule", "skip_reason": excluded.get(rid, "gone"),
                    "ask_reasons": [], "attachments": [], "updated": rfc3339(now)})
        row.pop("answered", None)
        write_json_0600(path, row)


def _empty_survey() -> Dict[str, int]:
    return {"meetings": 0, "conference": 0, "recorded": 0, "recordings": 0, "notes": 0, "network": 0}


def _tally_survey(items: Sequence[Dict[str, Any]], net_keys: Set[Tuple[str, str]]) -> Dict[str, int]:
    """Compute counts-only survey totals for one calendar or for merged meetings."""
    sv = _empty_survey()
    for c in items:
        if c["key"] in net_keys:
            sv["network"] += 1
            continue
        sv["meetings"] += 1
        if c["conference"]:
            sv["conference"] += 1
        rec_n = sum(1 for a in c["attachments"] if a["kind"] == "recording")
        notes_n = sum(1 for a in c["attachments"] if a["kind"] == "notes")
        if rec_n:
            sv["recorded"] += 1
        sv["recordings"] += rec_n
        sv["notes"] += notes_n
    return sv


def plan(
    calendars_events: Union[Dict[str, Sequence[Dict[str, Any]]], Callable[[], Dict[str, Sequence[Dict[str, Any]]]]],
    cal_sources: Sequence[str],
    orgs: Union[Sequence[Dict[str, Any]], Callable[[], Tuple[Sequence[Dict[str, Any]], Sequence[Dict[str, Any]]]]],
    org_errors: Sequence[Dict[str, Any]],
    common_mod: Any = None,
    now: Optional[datetime.datetime] = None,
    days: int = DEFAULT_DAYS,
    state_dir: Optional[Path] = None,
    log_path: Optional[Path] = None,
    own_list_path: Optional[Path] = None,
    repos_path: Optional[Path] = None,
    network_fn: Callable[[str], Optional[str]] = network_of,
) -> Dict[str, Any]:
    """Collect profiles and events, then persist under one lock; live readers pass callbacks, not snapshots."""
    st_dir = state_dir or default_state_dir()
    with _locked(st_dir):
        if callable(orgs):
            orgs, org_errors = orgs()
        events = calendars_events() if callable(calendars_events) else calendars_events
        return _plan_locked(events, cal_sources, orgs, org_errors, common_mod, now, days, st_dir,
                            log_path, own_list_path, repos_path, network_fn)


def _plan_locked(
    calendars_events: Dict[str, Sequence[Dict[str, Any]]], cal_sources: Sequence[str],
    orgs: Sequence[Dict[str, Any]], org_errors: Sequence[Dict[str, Any]], common_mod: Any,
    now: Optional[datetime.datetime], days: int, st_dir: Path, log_path: Optional[Path],
    own_list_path: Optional[Path], repos_path: Optional[Path], network_fn: Callable[[str], Optional[str]],
) -> Dict[str, Any]:
    """Assign and save the collected events while plan() holds the collection-to-persistence lock."""
    now_utc = (now or datetime.datetime.now(datetime.timezone.utc)).astimezone(datetime.timezone.utc)
    tmin = now_utc - datetime.timedelta(days=days)
    now_iso = rfc3339(now_utc)
    own_list, own_err = read_own_list(own_list_path)
    conf_scopes, torn_registry = read_scope_registry(common_mod, repos_path)
    covered = {o.get("scope") for o in orgs if o.get("scope")}
    missing_scopes = [s for s in conf_scopes if s not in covered]
    mine = {c.lower() for c in cal_sources}

    by_key: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    refused: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    excluded: Dict[str, str] = {}
    per_cal_raw: Dict[str, List[Dict[str, Any]]] = {src: [] for src in cal_sources}
    for src in cal_sources:
        src_mine = mine | {src.lower()}
        for ev in calendars_events.get(src) or ():
            parsed = _parse_ended_event(ev, src, src_mine, tmin, now_utc)
            if parsed is not None:
                by_key.setdefault(parsed["key"], []).append(parsed)
                per_cal_raw[src].append(parsed)
            elif isinstance(ev, dict):
                refused.setdefault(invite_key(ev), []).append(_guest_facts(ev, src_mine))
                me = next((a for a in ev.get("attendees") or () if isinstance(a, dict) and a.get("self")), {})
                reason = "cancelled" if ev.get("status") == "cancelled" else (
                    "declined" if me.get("responseStatus") == "declined" else "ineligible")
                excluded[opaque_id(invite_key(ev))] = reason

    merged = [_merge_copies(copies, refused.get(key, ())) for key, copies in by_key.items()]
    net_keys = {k for evs in calendars_events.values() for k in _network_keys(evs or (), network_fn)}
    excluded.update({opaque_id(k): "network" for k in net_keys})
    per_cal_survey = {src: _tally_survey(per_cal_raw[src], net_keys) for src in cal_sources}
    total = _tally_survey(merged, net_keys)

    rows: List[Dict[str, Any]] = []
    owner_counts = {"own": 0, "org": 0, "ask": 0, "network": total["network"]}
    errors = [e.get("error", str(e)) for e in org_errors]
    whose_map, whose_err = read_whose(st_dir)
    for mt in sorted(merged, key=lambda m: (m["end"], m["id"])):
        if mt["key"] in net_keys:
            continue
        owner, owner_by, reasons = _classify_meeting(
            mt, orgs, org_errors, own_list, missing_scopes, torn_registry, own_err, whose_map, whose_err,
        )
        ans_at = whose_map[mt["id"]]["answered"] if owner_by == "whose" and mt["id"] in whose_map else None
        row = _write_state_row(st_dir, mt, owner, owner_by, reasons, now_iso, errors, answered=ans_at)
        rows.append({k: row[k] for k in PRINTED if k in row})
        owner_counts["own" if owner == "own" else "ask" if owner == "ask" else "org"] += 1
    _skip_unplanned(st_dir, {r["id"] for r in rows}, excluded, tmin, now_utc, errors)

    if torn_registry:
        what = "the regatta core is not found" if common_mod is None else "repo registry is unreadable"
        errors.append(f"{what}: every meeting without a saved answer asks")
    if own_err:
        errors.append(own_err)
    if whose_err:
        errors.append(whose_err)

    append_log_0600(
        log_path,
        (f"plan\tdays={days} meetings={total['meetings']} conference={total['conference']} "
         f"recorded={total['recorded']} recordings={total['recordings']} notes={total['notes']} "
         f"own={owner_counts['own']} org={owner_counts['org']} ask={owner_counts['ask']} "
         f"network={owner_counts['network']} missing_scopes={len(missing_scopes)}"),
    )
    return {
        "days": days,
        "at": now_iso,
        "meetings": rows,
        "missing_scope_profiles": missing_scopes,
        "torn_registry": torn_registry,
        "errors": errors,
        "counts": owner_counts,
        "survey": {"calendars": per_cal_survey, "total": total},
    }


def answer_whose(
    rec_id: str,
    owner: str,
    orgs: Sequence[Dict[str, Any]],
    org_errors: Sequence[Dict[str, Any]],
    state_dir: Optional[Path] = None,
    log_path: Optional[Path] = None,
    now: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """Record a human `whose` answer (`own` or an organization profile name) for opaque `rec_id`."""
    if not isinstance(rec_id, str) or not OPAQUE_ID_RE.match(rec_id):
        raise ValueError(f"invalid recording id {rec_id!r}")
    owner = (owner or "").strip()
    valid_names = sorted(o["name"] for o in orgs)
    if owner != "own":
        if org_errors:
            raise ValueError("organization profiles have errors; fix them before assigning a profile")
        if owner not in valid_names:
            known = ", ".join(["own"] + valid_names)
            raise ValueError(f"unknown owner {owner!r} (expected one of: {known})")
    st_dir = state_dir or default_state_dir()
    row_path = st_dir / "meetings" / (rec_id + ".json")
    if not row_path.is_file():
        raise ValueError(f"unknown recording id {rec_id} (run `navigate recordings plan` first)")
    with _locked(st_dir):
        whose_map, whose_err = read_whose(st_dir)
        if whose_err:
            raise ValueError(whose_err)
        try:
            row = json.loads(row_path.read_text(encoding="utf-8"))
            if not isinstance(row, dict):
                raise ValueError("state row is not an object")
        except (OSError, ValueError, RecursionError) as e:
            raise ValueError(f"cannot read state row {rec_id}: {e}")
        if row.get("owner") == "skipped":
            raise ValueError(f"recording {rec_id} is skipped; run `navigate recordings plan` after the event is eligible")
        now_iso = rfc3339(now or datetime.datetime.now(datetime.timezone.utc))
        whose_map[rec_id] = {"owner": owner, "answered": now_iso, "end": str(row.get("end") or "")}
        write_json_0600(st_dir / "whose.json", whose_map)
        row.update({"owner": owner, "owner_by": "whose", "ask_reasons": [], "answered": now_iso, "updated": now_iso})
        if owner != "own":
            row["attachments"] = []
        write_json_0600(row_path, row)
    append_log_0600(log_path, f"whose\t{rec_id} placed")
    return row


def days_to_reach(row: Dict[str, Any], now: Optional[datetime.datetime] = None) -> Optional[int]:
    """The `--days` a plan needs to fill in an `own` row's file ids; 0 where no plan reaches that far back.

    None where none are owed, or the default plan reaches the meeting for a day yet.
    """
    counts = row.get("counts") or {}
    if row.get("owner") != "own" or row.get("attachments") or not (counts.get("recordings") or counts.get("notes")):
        return None
    try:
        age = (now or datetime.datetime.now(datetime.timezone.utc)) - parse_rfc3339(str(row.get("end")))
    except ValueError:
        return None
    if age < datetime.timedelta(days=DEFAULT_DAYS - 1):     # a day's room for the plan to be run in, here and below
        return None
    return min(age.days + 2, MAX_DAYS) if age.days < MAX_DAYS else 0


def format_plan(res: Dict[str, Any]) -> str:
    """Format opaque plan rows, missing confidential scope profiles, and per-calendar survey counts."""
    lines: List[str] = []
    if res["missing_scope_profiles"]:
        lines.append("missing confidential scope profiles: " + ", ".join(res["missing_scope_profiles"]))
    for row in res["meetings"]:
        c = row["counts"]
        conf = "yes" if row["conference"] else "no"
        why = ("  reasons=" + ",".join(row["ask_reasons"])) if row["ask_reasons"] else ""
        lines.append(
            f"{row['id']}  {row['end']}  {row['owner']}  conference={conf}  "
            f"recordings={c['recordings']}  notes={c['notes']}{why}"
        )
    for cal, sv in res["survey"]["calendars"].items():
        lines.append(
            f"survey {cal}: meetings={sv['meetings']} conference={sv['conference']} "
            f"recorded={sv['recorded']} recordings={sv['recordings']} "
            f"notes={sv['notes']} network={sv['network']}"
        )
    tot = res["survey"]["total"]
    lines.append(
        f"survey total: meetings={tot['meetings']} conference={tot['conference']} "
        f"recorded={tot['recorded']} recordings={tot['recordings']} "
        f"notes={tot['notes']} network={tot['network']}"
    )
    return "\n".join(lines)
