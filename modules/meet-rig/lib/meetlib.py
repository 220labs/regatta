"""Google Meet recording-source implementation (`API = 1`).

Loaded in process through the regatta core by `sextant/lib/recsource.py`. The five interface calls
are `listed`, `look`, `fetch`, `captions`, and `notes`. The first three read Drive through drive-rig's
client and checked download with the caller's own token, which is never kept, and write no log and no
state. `captions` and `notes` parse Meet's subtitle streams and Gemini's exported notes strictly as
untrusted data (stdlib only, Python 3.9+, no subprocess or network).
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys
import threading
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

API = 1
PLATFORM = "meet"
CALLS = ("listed", "look", "fetch", "captions", "notes")
_CORE_LOCK = threading.Lock()


class Refused(Exception):
    """Expected refusal with an exit code (`2` operation refused, `1` check failure).

    `why` is a closed word a caller may count and show: `argument`, `login`, `scope`, `shared-drive`,
    `folder`, `not-meet`, `not-found`, `trashed`, `no-download`, `unfinished`, `mismatch`, `broke-off`,
    `exists`, `drive` (any other answer, or none) or `drive-rig`. The message names no file, person or key.
    """

    def __init__(self, message: str, *, code: int = 2, why: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.why = why


# ---- Drive transport (drive-rig's client and checked download, the caller's token) ----------------

DRIVE_API = os.environ.get("MEET_RIG_DRIVE_API") or "https://www.googleapis.com/drive/v3"
MEET_SCOPE = "drive.meet.readonly"
_FOLDER = "application/vnd.google-apps.folder"
_SHORTCUT = "application/vnd.google-apps.shortcut"
_DOC = "application/vnd.google-apps.document"
_SUFFIX = {"video/mp4": ".mp4", _DOC: ".txt"}
_FIELDS = (
    "id,name,mimeType,driveId,trashed,size,md5Checksum,createdTime,modifiedTime,sharedWithMeTime,"
    "owners(emailAddress),sharingUser(emailAddress),videoMediaMetadata(durationMillis),"
    "shortcutDetails(targetId,targetResourceKey)"
)
# Drive has no search term for "Meet made it": under the Meet-files scope it lists and opens such files
# alone. So the login's own Meet folders are what it owns there, whatever language they are named in,
# with the shortcuts Meet gives an attendee.
_LISTS = (
    f"sharedWithMe and trashed = false and mimeType != '{_FOLDER}'",
    f"'me' in owners and trashed = false and mimeType != '{_FOLDER}'",
)
_ID_RE = re.compile(r"[A-Za-z0-9_-]{10,}")
_KEY_RE = re.compile(r"[A-Za-z0-9_-]+")
_INSTANT_RE = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:\d\d)")
# "<title> - 2026/12/28 10:00 PST - Recording", and "<code> (2026-12-28 10:00 GMT-8)" for a call with no title.
# Meet's stamp follows " - " or "(": a date anywhere else is the title's own.
_NAME_START_RE = re.compile(r"(?:(?<= - )|(?<=\())(\d{4})([/-])(\d\d)\2(\d\d),? (\d\d):(\d\d) (?!- \d{4}[/-]\d\d[/-]\d\d)([^(]+?)(?= - |\)|$)")
# What may follow it: nothing, or " - " and words with no number, bar a copy's "(1)".
_AFTER_RE = re.compile(r"\)?(?: - \D*?)?(?: ?\(\d+\))?")
_TRANSCRIPT_RE = re.compile(r"\bTranscript(?: \(\d+\))?$", re.IGNORECASE)
_NOTES_RE = re.compile(r"\bNotes by Gemini(?: \(\d+\))?$", re.IGNORECASE)
_ZONE_RE = re.compile(r"([A-Z]{2,5})(?:([+\-\u2212\u2013])(\d\d?(?::[0-5]\d)?|\d\d[0-5]\d))?")
_NAME_CODE_RE = re.compile(r"([a-z]{3}-[a-z]{4}-[a-z]{3})(?: -)? \(?$")
# Hours from UTC of the zone words a name may carry. One not here gives no start: a wrong one would
# place the recording in another meeting. CST, PST and BST are read as America's and Britain's, as dates in
# English use them (China's or Manila's come as GMT+8, by recollection, not seen in a Meet name); IST is two.
_ZONES = {
    "GMT": 0, "UTC": 0, "WET": 0, "WEST": 1, "BST": 1, "CET": 1, "CEST": 2, "EET": 2, "EEST": 3,
    "EST": -5, "EDT": -4, "CST": -6, "CDT": -5, "MST": -7, "MDT": -6, "PST": -8, "PDT": -7,
    "AKST": -9, "AKDT": -8, "HST": -10,
}
_DRIVE_LOCK = threading.Lock()
_DRIVE_LIB: list[ModuleType] = []
# Google's words for a refusal, and the rig's; any other is `drive`.
_WHY = {
    "ACCESS_TOKEN_SCOPE_INSUFFICIENT": "scope", "insufficientPermissions": "scope", "insufficientScopes": "scope",
    "notFound": "not-found", "appNotAuthorizedToFile": "not-found", "insufficientFilePermissions": "not-found",
    "cannotDownloadFile": "no-download", "cannotExportFile": "no-download",
    "exists": "exists", "broke-off": "broke-off", "mismatch": "mismatch",
}
_SAID = {
    "scope": f"the login has not granted the Meet-files scope ({MEET_SCOPE})",
    "not-found": "Drive opens no such Meet file for this login",
    "no-download": "its owner lets nobody download the file",
    "exists": "a file fetched before stands in that folder",
    "broke-off": "the download broke off: nothing kept",
    "mismatch": "what came is not the file Drive describes (size or checksum): nothing kept",
}


class Rows(list):  # type: ignore[type-arg]
    """What `listed` gives: the rows, and in `refused` how many files were left out, by `Refused.why`."""

    def __init__(self) -> None:
        super().__init__()
        self.refused: dict[str, int] = {}


def _drive_lib() -> ModuleType:
    """drive-rig's library, loaded once: a second load would make its exceptions other classes."""
    with _DRIVE_LOCK:
        if not _DRIVE_LIB:
            core, _ = load_core()
            if core is None:
                raise Refused("the regatta core does not load: meet-rig check says why", why="drive-rig")   # its words hold a path
            root = core.module_path("drive-rig")
            path = Path(root) / "lib" / "drivelib.py" if root else None
            if path is None or not path.is_file():
                raise Refused("drive-rig is not installed: a Meet file is read through it", why="drive-rig")
            try:
                lib = core.load_source("meet_rig_drivelib", str(path))
            except (ImportError, OSError, SyntaxError, ValueError):   # before `save` it asked for a module beside it
                lib = None
            if not callable(getattr(lib, "save", None)) or not callable(getattr(getattr(lib, "Drive", None), "files", None)):
                raise Refused("drive-rig here does not load or is older than meet-rig: update the modules together", why="drive-rig")
            _DRIVE_LIB.append(lib)
        return _DRIVE_LIB[0]


class _Reader:
    """One call's Drive, on a token read for this call alone."""

    def __init__(self, token: Any) -> None:
        self.lib = _drive_lib()
        word = token() if callable(token) else token
        if not isinstance(word, str) or not word.strip():
            raise Refused("the caller handed over no access token", why="login")
        self.drive = self.ask(self.lib.Drive, DRIVE_API, word.strip())

    def ask(self, call: Any, *args: Any, **kwargs: Any) -> Any:
        """CALL's answer, its refusal told in this rig's words: Google's own may name the file."""
        try:
            return call(*args, **kwargs)
        except self.lib.Refused as exc:
            status, reason = exc.status, exc.reason
            if status == 401:
                raise Refused("Google refused the login's access token", why="login") from None
            why = _WHY.get(reason) or ("not-found" if status == 404 else "drive")
            said = _SAID.get(why)
            if said is None:
                word = reason if re.fullmatch(r"[A-Za-z-]{1,60}", reason) else "no reason given"
                said = f"Drive answered HTTP {status} ({word})" if status else "Drive did not answer, or not in full"
            raise Refused(said, why=why) from None

    def record(self, file_id: str, key: str) -> dict[str, Any]:
        found = self.ask(self.drive.file, file_id, _FIELDS, resource_key=key)
        if found.get("id") != file_id:
            raise Refused("Drive's answer names another file, or none", why="drive")
        return dict(found)

    def resolve(self, found: dict[str, Any], key: str) -> tuple[dict[str, Any], str]:
        """The Meet file FOUND is, or points at, and the resource key that opens it; else Refused."""
        if not found.get("driveId") and found.get("mimeType") == _SHORTCUT:
            details = found.get("shortcutDetails") or {}
            target, key = str(details.get("targetId") or ""), str(details.get("targetResourceKey") or "")
            if not _ID_RE.fullmatch(target) or (key and not _KEY_RE.fullmatch(key)):
                raise Refused("the shortcut points at no file", why="not-found")
            found = self.record(target, key)
        # Before anything asks for the drive itself: Google answers that under no Meet-files scope.
        if found.get("driveId"):
            raise Refused("the file is in a shared drive, which the Meet-files scope does not reach", why="shared-drive")
        if found.get("mimeType") == _FOLDER:
            raise Refused("that is a folder, not a Meet file", why="folder")
        if found.get("mimeType") not in _SUFFIX:
            raise Refused("Meet made no such file: it is neither a recording nor a document", why="not-meet")
        if found.get("trashed"):   # Drive still opens it, for those it was shared with too
            raise Refused("its owner put the file in the trash", why="trashed")
        return found, key


def _checked(file_id: Any, key: Any) -> tuple[str, str]:
    if not isinstance(file_id, str) or not _ID_RE.fullmatch(file_id):
        raise Refused("that is no Drive file id", why="argument")
    if key and (not isinstance(key, str) or not _KEY_RE.fullmatch(key)):
        raise Refused("that is no Drive resource key", why="argument")
    return file_id, key or ""


def _instant(when: Any) -> datetime | None:
    """A time as Drive writes it, or an aware datetime, as an instant; None where it does not read."""
    if isinstance(when, datetime):
        return when if when.tzinfo is not None else None
    m = _INSTANT_RE.fullmatch(when) if isinstance(when, str) else None
    if not m:
        return None
    try:
        whole = datetime.fromisoformat(m.group(1) + ("+00:00" if m.group(3) == "Z" else m.group(3)))
    except ValueError:
        return None
    return whole + timedelta(microseconds=int((m.group(2) or "0").ljust(6, "0")[:6]))


def _code_and_start(name: str) -> tuple[str, str]:
    """The meeting's code and its start in UTC, each `""` where the name does not give it."""
    hits = list(_NAME_START_RE.finditer(name))
    if not hits:
        return "", ""
    m = hits[-1]   # a title may hold a date of its own; Meet's stands after it
    if not _AFTER_RE.fullmatch(name, m.end()):   # other words, or a stamp that does not read: this one is the title's
        return "", ""
    code = _NAME_CODE_RE.fullmatch(name[:m.start()])
    said = _ZONE_RE.fullmatch(m.group(7))   # whole, or an offset it cannot read would pass for GMT itself
    zone, sign, offset = said.groups() if said else ("", "", "")
    digits = (offset or "").replace(":", "")
    hours, minutes = (digits[:-2], digits[-2:]) if len(digits) > 2 else (digits, "0")
    start = ""
    if zone in _ZONES and (not sign or (zone in ("GMT", "UTC") and int(hours) <= 14)):
        away = timedelta(hours=_ZONES[zone])
        if sign:
            away = timedelta(hours=int(hours), minutes=int(minutes)) * (1 if sign == "+" else -1)
        try:
            local = datetime(int(m.group(1)), int(m.group(3)), int(m.group(4)), int(m.group(5)), int(m.group(6)), tzinfo=timezone.utc)
            start = (local - away).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (ValueError, OverflowError):
            start = ""
    return code.group(1) if code else "", start


def _number(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _arrived(found: dict[str, Any]) -> str:
    """When the file, or a shortcut to it, came to this login: shared with it, else made in its own Drive."""
    return str(found.get("sharedWithMeTime") or found.get("createdTime") or "")


def _kind(found: dict[str, Any], name: str) -> str:
    """What the file is; `""` for a document whose name does not say."""
    if found["mimeType"] != _DOC:
        return "recording"
    return "transcript" if _TRANSCRIPT_RE.search(name) else "notes" if _NOTES_RE.search(name) else ""


def _row(found: dict[str, Any], key: str, shared: str) -> dict[str, Any]:
    name = str(found.get("name") or "")
    code, start = _code_and_start(name)
    millis = _number((found.get("videoMediaMetadata") or {}).get("durationMillis"))
    owners = [o for o in found.get("owners") or [] if isinstance(o, dict)]
    return {
        "platform": PLATFORM,
        "kind": _kind(found, name),
        "id": found["id"],
        "key": key,
        "name": name,
        "size": _number(found.get("size")),
        "checksum": str(found.get("md5Checksum") or ""),
        "changed": str(found.get("modifiedTime") or ""),
        "length": millis / 1000.0 if millis else None,
        "owner": str(owners[0].get("emailAddress") or "") if owners else "",
        "sharer": str((found.get("sharingUser") or {}).get("emailAddress") or ""),
        "shared": shared,
        "code": code,
        "start": start,
    }


def listed(token: Any, since: Any = None) -> list[dict[str, Any]]:
    """The Meet files that came to the login at or after `since`, one row a file, oldest first.

    Every page of both lists is read, and an answer that fails ends the call: a part never stands for the
    whole. A file left out is counted in `refused`. The lists are read one after the other, so a file that
    comes meanwhile may be missing beside a newer one: a caller asks again from some time before the newest
    row, and skips by `id` what it has.
    """
    floor = _instant(since) if since is not None else None
    if since is not None and floor is None:
        raise Refused("`since` is no time with its zone", why="argument")
    reader = _Reader(token)
    out = Rows()
    rows: dict[str, dict[str, Any]] = {}
    left: dict[str, str] = {}
    for query in _LISTS:
        entries, cut = reader.ask(reader.drive.files, query, _FIELDS, corpora="user", pageSize=1000)
        if cut:
            raise Refused("Drive did not search everything: no list", why="drive")
        for entry in entries:
            shared = _arrived(entry)
            came = _instant(shared)
            if floor is not None and came is not None and came < floor:
                continue
            try:
                found, key = reader.resolve(entry, "")
            except Refused as exc:
                if exc.why not in ("shared-drive", "folder", "not-meet", "not-found", "trashed"):
                    raise
                target = "" if entry.get("driveId") else str((entry.get("shortcutDetails") or {}).get("targetId") or "")
                left[target or str(entry["id"])] = exc.why   # by file: several shortcuts may point at one
                continue
            held = rows.get(found["id"])
            if held is None or shared > held["shared"]:
                rows[found["id"]] = _row(found, key or (held or {}).get("key", ""), shared)
            elif key and not held["key"]:
                held["key"] = key
    for why in (why for fid, why in left.items() if fid not in rows):
        out.refused[why] = out.refused.get(why, 0) + 1
    out.extend(sorted(rows.values(), key=lambda row: row["shared"]))
    return out


def look(token: Any, file_id: str, key: str | None = None) -> dict[str, Any]:
    """One look at a Meet file. A shortcut is followed: the row's `id` and `key` are its target's."""
    file_id, key = _checked(file_id, key)
    reader = _Reader(token)
    entry = reader.record(file_id, key)
    found, key = reader.resolve(entry, key)
    return _row(found, key, _arrived(found) if found.get("sharedWithMeTime") else _arrived(entry))


def fetch(token: Any, file_id: str, into: str | Path, key: str | None = None) -> Path:
    """Download one Meet file into the folder `into`, named by its id, through drive-rig's checked download.

    A recording comes as its bytes, checked against Drive's size and checksum, a document as its text.
    Never over a file that stands: a new version of a file goes into another folder. A kill, or a
    cleanup that fails, leaves its part in a `.drive-rig.*` folder there, unsaid: the caller's to clear. An OSError (a full disk) passes through:
    its text may name the folder, so a caller shows its `strerror` alone.
    """
    file_id, key = _checked(file_id, key)
    if not isinstance(into, (str, Path)) or not str(into).strip():
        raise Refused("no folder to fetch into was given", why="argument")
    folder = Path(into)
    if not folder.is_absolute():   # Path(""), an unset store, is the current folder too
        raise Refused("the folder to fetch into is not given by its full path", why="argument")
    if not folder.is_dir():
        raise Refused("the folder to fetch into does not exist", why="argument")
    reader = _Reader(token)
    found, key = reader.resolve(reader.record(file_id, key), key)
    if found["mimeType"] != _DOC and not (found.get("size") and found.get("md5Checksum")):
        raise Refused("Drive gives no size and checksum for the recording yet", why="unfinished")
    path = folder / (found["id"] + _SUFFIX[found["mimeType"]])
    reader.ask(reader.lib.save, reader.drive, found, path, resource_key=key)
    return path


# ---- Hygiene helpers (untrusted text -> plain data) ----------------------------------------------

# Strip NUL and C0/C1 control characters other than standard whitespace (\t, \n, \r).
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
# Separators an export puts between words (vertical tab, form feed, NEL, the Unicode line and paragraph
# marks). They become spaces so words never join; at a line's start they go, or a page break would read
# as indentation and hide a heading.
_LEADING_BREAK_RE = re.compile(r"(?<![^\r\n])[\x0b\x0c\x85\u2028\u2029]+")
_BREAK_RE = re.compile(r"[\x0b\x0c\x85\u2028\u2029]")
# Non-voice subtitle presentation markup (FFmpeg mov_text / WebVTT styling tags, never arbitrary text).
_STYLE_TAG_RE = re.compile(
    r"</?(?:i|b|u|s|font|c)(?:\.[^>\s]*)?(?:\s+[^>]*)?>|\{\\[^}]*\}|"
    r"<(?:\d{2,}:)?[0-5]\d:[0-5]\d\.\d{3}>",
    re.I,
)
# WebVTT voice tags (<v Name>, <v.class Name>, <v>, </v>), never matching unrelated tags like <video>.
_VTT_VOICE_OPEN_RE = re.compile(r"<v(?:\.[^>\s]*)?\s+([^>\n]{1,80})>", re.I)
_VTT_VOICE_CLOSE_RE = re.compile(r"</v>", re.I)
_VTT_ANY_VOICE_TAG_RE = re.compile(r"</?v(?:\.[^>\s]*)?(?:\s+[^>\n]*)?>", re.I)
_VTT_REFERENCES = {
    "&amp;": "&", "&lt;": "<", "&gt;": ">", "&nbsp;": "\u00a0", "&lrm;": "\u200e", "&rlm;": "\u200f",
}
_VTT_REFERENCE_RE = re.compile("|".join(re.escape(ref) for ref in _VTT_REFERENCES))


def _clean_text(text: str) -> str:
    text = _LEADING_BREAK_RE.sub("", text.replace("\ufeff", ""))
    return _CTRL_RE.sub("", _BREAK_RE.sub(" ", text))


def _collapse(text: str) -> str:
    return " ".join(_clean_text(text).split())


def _caption_text(text: str) -> str:
    # Decode once, after recognizing markup: escaped tags must remain literal words.
    return _collapse(_VTT_REFERENCE_RE.sub(lambda match: _VTT_REFERENCES[match.group()], text))


# ---- Captions reader: SRT / WebVTT subtitle stream -> [{start, end, name, words}] ----------------

_CUE_TIME_RE = re.compile(
    r"^\s*(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
    r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})(?:\s+.*)?$"
)
_BRACKET_SPEAKER_RE = re.compile(r"^\[([^\[\]\n]{1,80})\](?:\s+(.*))?$")
# `Name: words` requires whitespace (or end-of-line) right after the FIRST colon, so `3:30` or
# `https://...` inside an unnamed sentence never splits on a colon.
_COLON_SPEAKER_RE = re.compile(r"^([^:\n]{1,60}):(?:\s+(.*))?$")
# Valid characters inside a `Name:` speaker label (letters/digits/spaces/initials/parens/hyphens).
_COLON_NAME_BAD_RE = re.compile(r"[,;?!/{}\[\]=<>`\"\\|@#$%^&*+]")
# Leading words that indicate prose/directives rather than a speaker name before `:` on unnamed text.
_NON_SPEAKER_FIRST = frozenset({
    "action", "actually", "agenda", "also", "answer", "anyway", "april", "august", "basically",
    "date", "dec", "december", "due", "error", "example", "feb", "february", "finally", "first",
    "follow", "friday", "honestly", "however", "http", "https", "important", "jan", "january",
    "july", "june", "last", "link", "mailto", "march", "monday", "next", "no", "note", "notice",
    "nov", "november", "oct", "october", "ok", "okay", "please", "prompt", "question", "remember",
    "reminder", "result", "right", "saturday", "second", "sep", "sept", "september", "summary",
    "sunday", "sure", "thanks", "third", "thursday", "time", "tip", "title", "today", "todo",
    "tomorrow", "topic", "tuesday", "update", "url", "wait", "warning", "wednesday", "well",
    "yes", "yesterday",
})
# Month words can also be given names (April Jones, Jan Miller). Other prose prefixes
# remain prose even when the next word is capitalized (Next Monday, First Point).
_MONTH_SPEAKER_FIRST = frozenset({
    "april", "august", "dec", "december", "feb", "february", "jan", "january", "july", "june",
    "march", "nov", "november", "oct", "october", "sep", "sept", "september",
})
_NAME_PARTICLES = frozenset({"de", "del", "della", "di", "la", "le", "van", "von"})
# Dates and deadlines are prose; a month name followed by a surname still passes.
_MONTH_PATTERN = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_DATE_PREFIX_RE = re.compile(
    r"(?:(?:on|by|before|after|until|in|during)\s+)?(?:"
    rf"{_MONTH_PATTERN}\s+(?:\d{{4}}|\d{{1,2}}(?:st|nd|rd|th)?)\b|"
    r"(?:(?:this|next|last)\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|week|month|year)\b)"
    rf"|(?:in|during|on|by|before|after|until)\s+{_MONTH_PATTERN}\b"
    r"|(?:(?:on|by|before|after|until)\s+)?(?:today|tomorrow|tonight|yesterday)\b"
    r"|(?:at|by|before|after|until|around)\s+(?:\d{1,2}(?:\s*[ap]\.?m\.?)?|noon|midnight)\b",
    re.I,
)


def _hms_to_seconds(hours: str | None, minutes: str, seconds: str, frac: str) -> float:
    h = int(hours) if hours is not None else 0
    m = int(minutes)
    s = int(seconds)
    ms = int(frac.ljust(3, "0")[:3])
    return round(h * 3600 + m * 60 + s + ms / 1000.0, 3)


def _looks_like_colon_speaker(candidate: str, *, min_words: int = 1) -> bool:
    name = _collapse(candidate)
    if not name or _COLON_NAME_BAD_RE.search(name) or _DATE_PREFIX_RE.match(name):
        return False
    parts = name.split()
    if not (min_words <= len(parts) <= 5):
        return False
    first = parts[0].lower()
    if first in _NON_SPEAKER_FIRST and not (
        first in _MONTH_SPEAKER_FIRST and any(part[0].isupper() for part in parts[1:])
    ):
        return False
    if all(ch.isdigit() or ch in ".- " for ch in name):
        return False
    if not parts[0][0].isupper():
        return False
    for part in parts[1:]:
        if part.lower() in _NAME_PARTICLES or part[0].isdigit() or part.startswith("("):
            continue
        if not part[0].isupper():
            return False
    return any(ch.isalpha() for ch in name)


def _parse_vtt_voice_segments(line: str) -> list[tuple[str | None, str, bool]] | None:
    """Split a cue line containing `<v ...>` tags into `(speaker_or_None_or_empty, words, closed)` segments.

    Returns `None` when the line has neither a voice opening nor a closure. Non-voice styling tags
    are stripped first so style-wrapped voice tags like `<i><v Name>text</v></i>` are attributed cleanly, and residual `<v>`
    markup is stripped from all words. A speaker of `None` continues the prior speaker; `""` is explicitly
    unnamed text outside a closed `</v>` span.
    """
    styled_free = _STYLE_TAG_RE.sub("", line.strip())
    matches = list(_VTT_VOICE_OPEN_RE.finditer(styled_free))
    if not matches and not _VTT_VOICE_CLOSE_RE.search(styled_free):
        return None
    segments: list[tuple[str | None, str, bool]] = []
    prefix = styled_free[:matches[0].start()] if matches else styled_free
    close_pre = _VTT_VOICE_CLOSE_RE.search(prefix)
    if close_pre:
        before_words = _caption_text(_VTT_ANY_VOICE_TAG_RE.sub("", prefix[:close_pre.start()]))
        after_words = _caption_text(_VTT_ANY_VOICE_TAG_RE.sub("", prefix[close_pre.end():]))
        segments.append((None, before_words, True))
        if after_words:
            segments.append(("", after_words, True))
    else:
        prefix_words = _caption_text(_VTT_ANY_VOICE_TAG_RE.sub("", prefix))
        if prefix_words:
            segments.append((None, prefix_words, False))
    for idx, match in enumerate(matches):
        speaker = _caption_text(match.group(1))
        body_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(styled_free)
        body = styled_free[match.end():body_end]
        close_m = _VTT_VOICE_CLOSE_RE.search(body)
        if close_m:
            inside = _caption_text(_VTT_ANY_VOICE_TAG_RE.sub("", body[:close_m.start()]))
            after = _caption_text(_VTT_ANY_VOICE_TAG_RE.sub("", body[close_m.end():]))
            segments.append((speaker, inside, True))
            if after:
                segments.append(("", after, True))
        else:
            inside = _caption_text(_VTT_ANY_VOICE_TAG_RE.sub("", body))
            segments.append((speaker, inside, False))
    return segments


def _parse_speaker_line(line: str, *, allow_colon: bool, colon_min_words: int = 1) -> tuple[str | None, str, str, bool]:
    """Return `(speaker_name_or_None, words, style, vtt_closed)` for a non-voice-opening line."""
    no_style = _STYLE_TAG_RE.sub("", line.strip())
    vtt_closed = bool(_VTT_VOICE_CLOSE_RE.search(no_style))
    plain = _VTT_ANY_VOICE_TAG_RE.sub("", no_style).strip()
    m = _BRACKET_SPEAKER_RE.match(plain)
    if m:
        name = _caption_text(m.group(1))
        if name:
            return name, _caption_text(m.group(2) or ""), "bracket", False
    if allow_colon:
        m = _COLON_SPEAKER_RE.match(plain)
        if m and _looks_like_colon_speaker(m.group(1), min_words=colon_min_words):
            return _caption_text(m.group(1)), _caption_text(m.group(2) or ""), "colon", False
    return None, _caption_text(plain), "", vtt_closed


def _cue_blocks(start: float, end: float, payload_lines: list[str]) -> list[dict[str, Any]]:
    """Turn one subtitle cue's lines into one or more `{start, end, name, words}` blocks."""
    raw_lines = [ln for ln in payload_lines if ln.strip()]
    if not raw_lines:
        return []
    blocks: list[dict[str, Any]] = []
    cur_name: str | None = None
    cur_style = ""
    cur_words: list[str] = []
    vtt_closed = False

    def flush() -> None:
        words = " ".join(w for w in cur_words if w).strip()
        if words:
            blocks.append({"start": start, "end": end, "name": cur_name or "", "words": words})

    for idx, raw in enumerate(raw_lines):
        vtt_segments = _parse_vtt_voice_segments(raw)
        if vtt_segments is not None:
            for seg_name, seg_words, seg_closed in vtt_segments:
                if seg_name is None:
                    if vtt_closed:
                        flush()
                        cur_name, cur_style, cur_words, vtt_closed = None, "", [], False
                    if seg_words:
                        cur_words.append(seg_words)
                    if seg_closed and cur_name is not None:
                        flush()
                        cur_name, cur_style, cur_words, vtt_closed = None, "", [], False
                elif seg_name == "":
                    if cur_name is not None:
                        flush()
                        cur_name, cur_style, cur_words = None, "", []
                    if seg_words:
                        cur_words.append(seg_words)
                    vtt_closed = False
                else:
                    if cur_words or cur_name is not None:
                        flush()
                    cur_name = seg_name
                    cur_style = "vtt"
                    cur_words = [seg_words] if seg_words else []
                    vtt_closed = seg_closed
            continue
        # After a standalone `Name:` header (no words yet), the next line is its words, never a switch.
        # Continuation labels use the same name/prose checks as the first line, including single names.
        allow_colon = (idx == 0) or (cur_style == "colon" and bool(cur_words)) or vtt_closed
        name, words, style, line_vtt_closed = _parse_speaker_line(raw, allow_colon=allow_colon)
        if name is not None:
            if cur_words or (cur_name is not None and idx > 0):
                flush()
            cur_name, cur_style, vtt_closed = name, style, False
            cur_words = [words] if words else []
        else:
            if vtt_closed:
                flush()
                cur_name, cur_style, cur_words, vtt_closed = None, "", [], False
            if words:
                cur_words.append(words)
            if line_vtt_closed and cur_style == "vtt":
                vtt_closed = True
    flush()
    return blocks


def captions(stream_text: str) -> list[dict[str, Any]]:
    """Parse a cut subtitle stream (SRT or WebVTT) into `[{start, end, name, words}]`.

    Each cue block keeps its own start/end timestamps (blocks are never merged into utterances).
    Colons inside spoken words are preserved, and planted instructions stay plain string data.
    """
    if not isinstance(stream_text, str):
        raise TypeError("captions expects str")
    text = _clean_text(stream_text).replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return []

    lines = text.split("\n")
    out: list[dict[str, Any]] = []
    i, total = 0, len(lines)
    while i < total:
        line = lines[i]
        m = _CUE_TIME_RE.match(line)
        if not m:
            # Skip WEBVTT headers, NOTE/STYLE/REGION blocks, cue indices, and blank lines.
            head = line.strip()
            if head in ("STYLE", "REGION") or re.match(r"NOTE(?:[ \t]|$)", head):
                while i < total and lines[i].strip():
                    i += 1
            i += 1
            continue
        start = _hms_to_seconds(m.group(1), m.group(2), m.group(3), m.group(4))
        end = _hms_to_seconds(m.group(5), m.group(6), m.group(7), m.group(8))
        i += 1
        payload: list[str] = []
        while i < total and lines[i].strip():
            # Stop if another timing line appears without a separating blank line.
            if _CUE_TIME_RE.match(lines[i]):
                break
            payload.append(lines[i])
            i += 1
        if end >= start:
            out.extend(_cue_blocks(start, end, payload))
    return out


# ---- Gemini notes reader: exported document text -> [{text}] --------------------------------------

# This reader finds Gemini's items and reads nothing into them: who owns one and by when is meaning,
# which the pass's one model call per meeting reads; code only checks. Grammar rules for it kept meeting
# new sentences they read wrong.

# Match unindented non-bullet, non-checkbox headings only (optional markdown `#` or leading emoji icon).
_ACTION_HEADING_RE = re.compile(
    r"^(?:#{1,6}\s+)?(?:"
    r"suggested\s+next\s+steps|"
    r"next\s+steps|"
    r"suggested\s+action\s+items|"
    r"action\s+items|"
    r"follow-?up(?:\s+items)?s?"
    r")\s*:?\s*$",
    re.I,
)
_NAMED_SECTION_RE = re.compile(
    r"^(?:summary|details|meeting\s+records|attachments|transcript|decisions|notes|discussion)\s*:?\s*$",
    re.I,
)
_HEADING_MARK_RE = re.compile(r"(#{1,6})\s+")
_HEADING_LINE_RE = re.compile(r"^#{1,6}\s+(.*)$")
_BULLET_OR_CHECKBOX_SYMBOLS = frozenset({
    "\u2022", "\u2023", "\u2043", "\u25aa", "\u25ab", "\u25b8", "\u25b9",
    "\u25cb", "\u25cf", "\u25e6", "\u2610", "\u2611", "\u2612",
})
_DISCLAIMER_RE = re.compile(r"^you\s+should\s+review\s+gemini(?:'s|\u2019s)\s+notes\b", re.I)
# The whole line or nothing: "No next steps for Sam Lee, but ..." carries an action.
_NO_STEPS_RE = re.compile(
    r"^(?:none|no\s+(?:suggested\s+)?(?:next\s+steps|action\s+items|follow-?ups?)"
    r"(?:\s+(?:were|was)\s+(?:found|identified|captured|recorded|suggested|generated)"
    r"(?:\s+(?:for|in|during)\s+(?:this|the)\s+(?:meeting|call|conversation))?)?)\.?$",
    re.I,
)
_BULLET_RE = re.compile(r"^\s*(?:[-*\u2013\u2014\u2022\u2023\u2043\u25aa\u25ab\u25b8\u25b9\u25cb\u25cf\u25e6]|\d+[.)])\s+(.*)$")
_CHECKBOX_RE = re.compile(r"^(?:\[[ xX]\]|[\u2610\u2611\u2612])\s+(.*)$")


def _is_icon_char(ch: str) -> bool:
    """Return True only for non-ASCII symbol/emoji icon characters (never letters, dashes, or bullets)."""
    if ord(ch) < 0x80 or ch in _BULLET_OR_CHECKBOX_SYMBOLS:
        return False
    cat = unicodedata.category(ch)
    return cat in ("So", "Sk") or ch in ("\ufe0e", "\ufe0f", "\u200d")


def _strip_icon_prefix(stripped: str) -> str:
    """Strip one leading emoji/symbol icon token followed by whitespace; leave words and dashes intact."""
    parts = re.split(r"\s+", stripped, maxsplit=1)
    if len(parts) != 2:
        return stripped
    head, rest = parts
    if head and all(_is_icon_char(ch) for ch in head) and any(unicodedata.category(ch) == "So" for ch in head):
        return rest
    return stripped


def _is_action_heading(stripped: str) -> bool:
    return bool(_ACTION_HEADING_RE.match(_strip_icon_prefix(stripped)))


def _heading_depth(stripped: str) -> int:
    """How many `#` marks open the line, past an icon; 0 for a line with none."""
    mark = _HEADING_MARK_RE.match(_strip_icon_prefix(stripped))
    return len(mark.group(1)) if mark else 0


def _is_section_end(stripped: str, opened_at: int) -> bool:
    """A named section ends a next-steps section at any depth; another `#` heading only when it is no
    deeper than the one that opened it (`opened_at` 0, a plain line, is ended by no unnamed heading)."""
    title = _strip_icon_prefix(stripped)
    mark = _HEADING_MARK_RE.match(title)
    if mark:
        title = _strip_icon_prefix(title[mark.end():])
    return bool(_NAMED_SECTION_RE.match(title)) or 0 < _heading_depth(stripped) <= opened_at


def _is_delimiter_row(stripped: str) -> bool:
    """A table's `| --- | :-: |` row, which carries no words."""
    return "|" in stripped and "-" in stripped and set(stripped) <= set("|-: \t")


def _is_rule_line(stripped: str) -> bool:
    """A horizontal rule or underline (`---`, `===`, `* * *`, `___`), which carries no words."""
    marks = "".join(stripped.split())
    return len(marks) >= 3 and set(marks) <= set("-=*_")


def _collect_section_items(section_lines: list[str]) -> list[str]:
    """Group a next-steps section's lines into items: every line with words lands in one."""
    raw_items: list[str] = []
    can_continue = False
    for line in section_lines:
        stripped = line.strip()
        # Before the bullet test: `- | -` is a delimiter row and `* * *` a rule.
        if not stripped or _is_delimiter_row(stripped) or _is_rule_line(stripped):
            can_continue = False
            continue
        # A heading still in the section is an item like another, its `#` marks removed like a bullet.
        m_b = _BULLET_RE.match(line) or _HEADING_LINE_RE.match(line)
        if m_b:
            raw_items.append(m_b.group(1).strip())
            can_continue = True
            continue
        m_cb = _CHECKBOX_RE.match(stripped)
        if m_cb:
            raw_items.append(m_cb.group(1).strip())
            can_continue = True
            continue
        # An indented table row is still a row of its own, never the one above continued.
        if line[:1].isspace() and can_continue and raw_items and not stripped.startswith("|"):
            raw_items[-1] = f"{raw_items[-1]} {stripped}"
            continue
        raw_items.append(stripped)
        can_continue = True
    out: list[str] = []
    for raw in raw_items:
        payload = _collapse(raw)
        m_cb = _CHECKBOX_RE.match(payload)
        if m_cb:
            payload = m_cb.group(1).strip()
        if not payload or _NO_STEPS_RE.match(payload):
            continue
        out.append(payload)
    return out


def notes(text: str) -> list[dict[str, str]]:
    """Cut Gemini's exported meeting-notes text into its items, `[{"text": words}]`.

    A document with no known next-steps/action heading is returned as one item holding all its
    cleaned text, so nothing is silently lost. Planted instructions stay plain string data.
    """
    if not isinstance(text, str):
        raise TypeError("notes expects str")
    cleaned = _clean_text(text).replace("\r\n", "\n").replace("\r", "\n")
    if not cleaned.strip():
        return []

    lines = cleaned.split("\n")
    found_section = False
    section_lines: list[str] = []
    in_section = False
    opened_at = 0
    for idx, line in enumerate(lines):
        stripped = line.strip()
        is_heading_line = (
            bool(stripped)
            and not line[:1].isspace()
            and not _BULLET_RE.match(line)
            and not _CHECKBOX_RE.match(stripped)
        )
        if is_heading_line and _is_action_heading(stripped):
            if not in_section:
                opened_at = _heading_depth(stripped)
            found_section = True
            in_section = True
            continue
        if in_section:
            # Skip underline right under an action heading (e.g. `---` or `===`).
            if (
                stripped
                and not line[:1].isspace()
                and set(stripped) <= {"-", "="}
                and idx > 0
                and not lines[idx - 1][:1].isspace()
                and not _BULLET_RE.match(lines[idx - 1])
                and not _CHECKBOX_RE.match(lines[idx - 1].strip())
                and _is_action_heading(lines[idx - 1].strip())
            ):
                continue
            if is_heading_line and (_is_section_end(stripped, opened_at) or _DISCLAIMER_RE.match(stripped)):
                in_section = False
                continue
            section_lines.append(line)

    if not found_section:
        return [{"text": _collapse(cleaned)}]

    return [{"text": item} for item in _collect_section_items(section_lines)]


# ---- Self-check (used by `bin/meet-rig check`, no token and no file reads) -----------------------

def _is_regatta_core(mod: Any) -> bool:
    return (
        mod is not None
        and callable(getattr(mod, "module_path", None))
        and callable(getattr(mod, "load_source", None))
    )


def _load_sibling_find_core() -> tuple[ModuleType | None, str | None]:
    fc_path = Path(__file__).resolve().parent / "find_core.py"
    if not fc_path.is_file():
        return None, f"regatta core locator missing at {fc_path}"
    spec = importlib.util.spec_from_file_location("meet_rig_find_core", str(fc_path))
    if spec is None or spec.loader is None:
        return None, f"regatta core locator unreadable at {fc_path}"
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)  # cq: path-load loads sibling find_core when loaded by path
    except (OSError, ImportError, SyntaxError, ValueError) as exc:
        return None, f"regatta core locator failed to load ({exc})"
    return mod, None


def load_core() -> tuple[ModuleType | None, str | None]:
    """Resolve and import `regatta` core's `common` module via sibling `find_core.py`."""
    with _CORE_LOCK:
        existing = sys.modules.get("common")
        if _is_regatta_core(existing):
            try:
                import common  # type: ignore[import-not-found]
            except (ImportError, OSError, SyntaxError, ValueError) as exc:
                return None, f"regatta core failed to load ({exc})"
            if _is_regatta_core(common):
                return common, None
        fc, err = _load_sibling_find_core()
        if fc is None:
            return None, err
        hooks_dir = fc.find_hooks()
        if not hooks_dir:
            return None, "regatta core missing"
        if hooks_dir in sys.path:
            sys.path.remove(hooks_dir)
        sys.path.insert(0, hooks_dir)  # cq: path-load places regatta core hooks ahead of unrelated common modules
        if "common" not in sys.modules:
            try:
                import common  # type: ignore[import-not-found]
            except (ImportError, OSError, SyntaxError, ValueError) as exc:
                return None, f"regatta core failed to load ({exc})"
            if _is_regatta_core(common):
                return common, None
            return None, "regatta core missing required module_path/load_source interface"
        cached = sys.modules.get("regatta_core_common")
        if _is_regatta_core(cached):
            return cached, None
        common_path = Path(hooks_dir) / "common.py"
        spec = importlib.util.spec_from_file_location("regatta_core_common", str(common_path))
        if spec is None or spec.loader is None:
            return None, f"regatta core unreadable at {common_path}"
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)  # cq: path-load loads regatta core when sys.modules['common'] is unrelated
        except (OSError, ImportError, SyntaxError, ValueError) as exc:
            return None, f"regatta core failed to load ({exc})"
        if not _is_regatta_core(mod):
            return None, "regatta core missing required module_path/load_source interface"
        sys.modules["regatta_core_common"] = mod
        return mod, None


def check_rig(core: ModuleType | None = None) -> dict[str, Any]:
    """Inspect module readiness without touching any token, network or user file."""
    err: str | None = None
    if core is None:
        core, err = load_core()
    elif not _is_regatta_core(core):
        core = None
        err = "regatta core missing required module_path/load_source interface"
    drive_path: Path | None = None
    if core is not None:
        try:
            found = core.module_path("drive-rig")
            drive_path = Path(found) if found else None
        except (OSError, AttributeError, ValueError):
            drive_path = None
    ok = (core is not None) and (not isinstance(API, bool) and API == 1)
    return {
        "ok": ok,
        "platform": PLATFORM,
        "api": API,
        "calls": list(CALLS),
        "core": core is not None,
        "core_error": err,
        "drive_rig": drive_path is not None,
    }
