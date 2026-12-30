#!/usr/bin/env python3
"""startword: deterministic parser for the start word ("<head> <when>") and `sparks drop`.

Reads the start word from a verbatim spoken or typed idea before shaping, cuts the clause
so shaping never sees it as part of the idea, and normalises `<when>` to the closed set:
  now | reset | reset+MIN | "YYYY-MM-DD HH:MM" | unparsed

Strengths:
  clause    its own clause (after a sentence break or the whole text); the only strength
            that may start work without a tap
  trailing  last words of the last clause with no break before them (as whisper writes a
            word said without a pause); never starts without a tap, never after a determiner

The template comes from config key `sextant/start-word` (lines joined with spaces, since
an overlay writes one word per line), defaulting to `cast off {when}` when absent. A
configured template without `{when}` or a head before `{when}` is refused.

Usage: startword.py [--template T]... [--now "YYYY-MM-DD HH:MM"] < words   (prints JSON)
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

DEFAULT_TEMPLATE = "cast off {when}"
CONFIG_KEY = "sextant/start-word"
STRENGTHS = ("clause", "trailing")
MODES = ("spoken", "typed")
ROAD_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

DROP_USAGE = (
    "usage: sparks drop (--text [TEXT|-] | --audio PATH) "
    "[--source ROAD] [--start WHEN] [--config PATH] [--dry-run] [--json]"
)
DROP_FLAGS = {"--text", "--audio", "--source", "--start", "--config", "--dry-run", "--json", "-h", "--help"}
DROP_VALUED = ("--text=", "--audio=", "--source=", "--start=", "--config=")

BREAK = r"[.,!?;:\u2014\u2013\r\n]"
HARD_BREAK_RE = re.compile(r"[.!?;:\u2014\u2013\r\n]")
MARKER_RE = re.compile(r"\[redacted: [a-z-]+ [\u00b7\u2022] [a-z0-9]{6}\]")   # what filing leaves for a withheld sentence
STRIP_CHARS = " \t\r\n.,;:!?\u2014\u2013"
MIN_UNITS = {"min", "mins", "minute", "minutes"}
HOUR_UNITS = {"hr", "hrs", "hour", "hours"}
WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "forty-five": 45, "sixty": 60, "ninety": 90, "half": 30,
    "an": 1, "a": 1,
}
DAYPART = {
    "morning": (9, 0), "noon": (12, 0), "afternoon": (14, 0), "evening": (19, 0),
    "night": (22, 0),
}
MAX_WHEN = 6  # words a <when> may hold; a longer tail is the idea itself, not a time
DETERMINERS = {
    "the", "a", "an", "this", "that", "what", "which", "whose",
    "my", "our", "your", "its", "their",
}


def _toks(s: str) -> List[str]:
    s = s.lower().replace("a.m.", "am").replace("p.m.", "pm").replace("a.m", "am").replace("p.m", "pm")
    s = re.sub(r"\bo['\u2019]clock\b", "oclock", s)
    return re.findall(r"\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2}|[0-9]+|[^\W\d_]+(?:-[^\W\d_]+)?", s)


def _num(t: str) -> Optional[int]:
    # ASCII digits only: `'²'.isdigit()` is True and int() of it raises (the landing review).
    return int(t) if t.isascii() and t.isdigit() else WORDS.get(t)


def _clock(ts: Sequence[str]) -> Tuple[Optional[List[int]], int]:
    """([h, m] or None, tokens used) from the head of TS: '7', '7 am', '7:30 pm', 'nine thirty'."""
    if not ts:
        return None, 0
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", ts[0])
    if m:
        h, mi, used = int(m.group(1)), int(m.group(2)), 1
    else:
        h = None if ts[0] in ("a", "an", "half") else _num(ts[0])
        if h is None or h > 23:
            return None, 0
        mi, used = 0, 1
        if len(ts) > 1 and ts[1] not in ("a", "an", "half"):
            m_val = _num(ts[1])
            if m_val is not None and m_val < 60:
                mi, used = m_val, 2
    if len(ts) > used and ts[used] in ("am", "pm"):
        if h == 0 or h > 12:
            return None, 0
        h = (h % 12) + (12 if ts[used] == "pm" else 0)
        used += 1
    return ([h, mi], used) if h < 24 and mi < 60 else (None, 0)


def validate_template(template: Any) -> str:
    """Return normalised template string or raise ValueError when invalid.

    A valid template carries `{when}` once with at least one head token before it and nothing
    after `{when}`.
    """
    if not isinstance(template, str):
        raise ValueError("start-word template must be text")
    norm = " ".join(template.split())
    if "{when}" not in norm:
        raise ValueError("start-word template must contain {when}")
    if norm.count("{when}") != 1:
        raise ValueError("start-word template must contain {when} once")
    head, tail = norm.split("{when}", 1)
    if not _toks(head):
        raise ValueError("start-word template needs words before {when}")
    if tail.strip():
        raise ValueError("start-word template must end with {when}")
    return norm


def template_from_lines(lines: Iterable[str]) -> str:
    """Join non-blank config lines into one validated template (overlay writes one word per line)."""
    joined = " ".join(str(line).strip() for line in lines if str(line).strip())
    if not joined:
        raise ValueError("sextant/start-word is empty")
    return validate_template(joined)


def load_templates(common_mod: Any = None, key: str = CONFIG_KEY, config_dir: Optional[Path] = None) -> Tuple[str, ...]:
    """Read `sextant/start-word` from config as a 1-tuple, defaulting to `(DEFAULT_TEMPLATE,)`
    when the key is absent. Raises ValueError when the file is unreadable or invalid."""
    if common_mod is not None:
        lines, why = common_mod.config_read(key)
        if why is not None:
            raise ValueError(f"{key}: {why}")
        if lines is None:
            return (DEFAULT_TEMPLATE,)
        return (template_from_lines(lines),)
    base = config_dir or Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config/regatta").expanduser()
    path = base / key
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return (DEFAULT_TEMPLATE,)
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"{key}: {exc}") from exc
    return (template_from_lines(raw.splitlines()),)


def _offset_minutes(ts: Sequence[str], allow_bare: bool) -> Optional[int]:
    """Parse `<N> <min|hour>` or `half [a|an] hour` (and bare `<N>` when allow_bare); mins > 0 or None."""
    if not ts:
        return None
    if ts[0] == "half":
        if len(ts) == 2 and ts[1] in HOUR_UNITS:
            return 30
        if len(ts) == 3 and ts[1] in ("a", "an") and ts[2] in HOUR_UNITS:
            return 30
        return None
    n = _num(ts[0])
    if n is None or n <= 0:
        return None
    if len(ts) == 1:
        return n if (allow_bare and ts[0] not in ("a", "an")) else None
    if len(ts) == 2:
        if ts[1] in MIN_UNITS:
            return n
        if ts[1] in HOUR_UNITS:
            return n * 60
    return None


def _fmt(d: datetime.datetime) -> str:
    """D as `YYYY-MM-DD HH:MM`, the year zero-padded: glibc's `%Y` writes year 1 as `1`."""
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d} {d.hour:02d}:{d.minute:02d}"


def when(ts: Sequence[str], now: datetime.datetime) -> Optional[str]:
    """The normalised <when> for tokens TS at NOW, or None when the tokens are no known time."""
    ts = [t for t in ts if t not in ("the", "please", "right", "o'clock", "oclock")]
    if ts in (["now"], ["immediately"], ["today"]):
        return "now"
    if len(ts) >= 2 and ts[0] in ("at", "after", "on") and ts[1] == "reset":
        ts = ts[1:]
    if ts and ts[0] == "reset":
        if len(ts) == 1:
            return "reset"
        if len(ts) >= 3 and ts[1] in ("plus", "and"):
            mins = _offset_minutes(ts[2:], allow_bare=True)
            return f"reset+{mins}" if mins else None
        return None
    if ts and ts[0] == "in":
        mins = _offset_minutes(ts[1:], allow_bare=False)
        if not mins:
            return None
        try:
            return _fmt(now + datetime.timedelta(minutes=mins))
        except OverflowError:
            return None
    if ts == ["tonight"]:
        return _fmt(now.replace(hour=22, minute=0)) if now.hour < 22 else "now"
    if ts and ts[0] == "tomorrow":
        try:
            day = now + datetime.timedelta(days=1)
        except OverflowError:
            return None
        rest = [t for t in ts[1:] if t != "at"]
        if not rest:
            hm = [9, 0]
        elif len(rest) == 1 and rest[0] in DAYPART:
            hm = list(DAYPART[rest[0]])
        else:
            hm, used = _clock(rest)
            if hm is None or used != len(rest):
                return None
        return _fmt(day.replace(hour=hm[0], minute=hm[1]))
    if ts and re.fullmatch(r"\d{4}-\d{2}-\d{2}", ts[0]):
        hm, used = _clock(ts[1:]) if len(ts) > 1 else ([9, 0], 0)
        if hm is None or used != len(ts) - 1:
            return None
        try:
            d = datetime.datetime.strptime(ts[0], "%Y-%m-%d")
        except ValueError:
            return None
        return _fmt(d.replace(hour=hm[0], minute=hm[1]))
    if ts and ts[0] == "at":
        hm, used = _clock(ts[1:])
        if hm is None or used != len(ts) - 1:
            return None
        t = now.replace(hour=hm[0], minute=hm[1])
        try:
            return _fmt(t if t > now else t + datetime.timedelta(days=1))
        except OverflowError:
            return None
    return None


def parse_when(raw: Any, now: Optional[datetime.datetime] = None) -> Optional[str]:
    """Normalise a `<when>` string (as passed to `sparks drop --start`), or None if invalid.

    Accepts already-normalised `reset+MIN` in addition to every phrase `when()` reads.
    """
    if not isinstance(raw, str):
        return None
    s = " ".join(raw.strip().lower().split())
    if not s:
        return None
    m = re.fullmatch(r"reset\+(\d+)", s)
    if m:
        mins = int(m.group(1))
        return f"reset+{mins}" if mins > 0 else None
    now = now or datetime.datetime.now().replace(second=0, microsecond=0)
    ts = _toks(s)
    if not ts or len(ts) > MAX_WHEN:
        return None
    return when(ts, now)


def _template_head(tpl: Any) -> Optional[List[str]]:
    if not isinstance(tpl, str) or "{when}" not in tpl:
        return None
    head_raw, after = tpl.split("{when}", 1)
    head = _toks(head_raw)
    return head if head and not after.strip() else None


def _strip_span(text: str, lo: int, hi: int) -> Tuple[int, int]:
    while lo < hi and text[lo] in STRIP_CHARS:
        lo += 1
    while hi > lo and text[hi - 1] in STRIP_CHARS:
        hi -= 1
    return lo, hi


def _is_protected_break(text: str, pos: int) -> bool:
    """True for `:` inside HH:MM and `.` inside a.m./p.m. (not clause boundaries)."""
    ch = text[pos]
    if ch == ":":
        return pos > 0 and pos + 1 < len(text) and text[pos - 1].isdigit() and text[pos + 1].isdigit()
    if ch == ".":
        if pos > 0 and pos + 1 < len(text) and text[pos - 1].lower() in ("a", "p") and text[pos + 1].lower() == "m":
            before_ok = pos < 2 or not text[pos - 2].isalpha()
            after_ok = pos + 2 >= len(text) or not text[pos + 2].isalpha()
            return before_ok and after_ok
    return False


def _split_clauses(text: str) -> List[Tuple[int, int]]:
    """Non-empty clause (start, end) spans, ignoring breaks inside HH:MM or a.m./p.m. and whitespace-only spans."""
    out: List[Tuple[int, int]] = []
    pos = 0
    for m in re.finditer(BREAK, text):
        if _is_protected_break(text, m.start()):
            continue
        if m.start() > pos and text[pos:m.start()].strip():
            out.append((pos, m.start()))
        pos = m.end()
    if pos < len(text) and text[pos:].strip():
        out.append((pos, len(text)))
    return out


def _has_hard_break(text: str, clauses: Sequence[Tuple[int, int]], start_idx: int, end_idx: int) -> bool:
    """True when any separator between clauses[start_idx..end_idx] carries a hard sentence break."""
    for k in range(start_idx, end_idx):
        if HARD_BREAK_RE.search(text[clauses[k][1]:clauses[k + 1][0]]):
            return True
    return False


def _parse_clause(
    text: str,
    clauses: Sequence[Tuple[int, int]],
    templates: Sequence[str],
    now: datetime.datetime,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    fallback = None
    for tpl in templates:
        head = _template_head(tpl)
        if not head:
            continue
        for place in ("end", "start"):
            for span in ((1, 2, 3) if place == "end" else (3, 2, 1)):
                if span > len(clauses) or (place == "end" and len(clauses) > 1 and span == len(clauses)):
                    continue
                a, b = (clauses[-span][0], clauses[-1][1]) if place == "end" else (clauses[0][0], clauses[span - 1][1])
                toks = _toks(text[a:b])
                if toks[:len(head)] != head:
                    continue
                tail = toks[len(head):]
                if not tail or len(tail) > MAX_WHEN:
                    continue
                w = when(tail, now)
                if w is None:
                    if (
                        place == "end"
                        and fallback is None
                        and (span == 1 or not _has_hard_break(text, clauses, len(clauses) - span, len(clauses) - 1))
                    ):
                        fallback = {
                            "found": True, "when": "unparsed", "raw": text[a:b].strip(),
                            "place": place, "strength": "clause", "template": tpl,
                            "rest": text.strip(), "rest_span": None,
                        }
                    continue
                lo, hi = _strip_span(text, 0, a) if place == "end" else _strip_span(text, b, len(text))
                return {
                    "found": True, "when": w, "raw": text[a:b].strip(), "place": place,
                    "strength": "clause", "template": tpl, "rest": text[lo:hi], "rest_span": (lo, hi),
                }, fallback
    return None, fallback


def _parse_trailing(
    text: str,
    clauses: Sequence[Tuple[int, int]],
    templates: Sequence[str],
    now: datetime.datetime,
) -> Optional[Dict[str, Any]]:
    a, b = clauses[-1]
    last = text[a:b]
    for tpl in templates:
        head = _template_head(tpl)
        if not head:
            continue
        pat = r"(?<![\w-])" + r"[\s\W]+".join(re.escape(h) for h in head) + r"(?![\w-])"
        hits = [m for m in re.finditer(pat, last, flags=re.IGNORECASE) if m.start() > 0]
        if not hits:
            continue
        m = hits[-1]
        tail = _toks(last[m.end():])
        before = _toks(last[:m.start()])
        if not tail or len(tail) > MAX_WHEN or (before and before[-1] in DETERMINERS):
            continue
        w = when(tail, now)
        if w is not None:
            lo, hi = _strip_span(text, 0, a + m.start())
            return {
                "found": True, "when": w, "raw": last[m.start():].strip(), "place": "end",
                "strength": "trailing", "template": tpl,
                "rest": text[lo:hi], "rest_span": (lo, hi),
            }
    return None


def parse(
    text: str,
    templates: Sequence[str] = (DEFAULT_TEMPLATE,),
    now: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """{'found', 'when', 'raw', 'place', 'strength', 'template', 'rest', 'rest_span'}: the start word in
    TEXT, as its own clause or trailing."""
    now = now or datetime.datetime.now().replace(second=0, microsecond=0)
    miss = {
        "found": False, "when": None, "raw": "", "place": "",
        "strength": "", "template": "", "rest": text.strip(), "rest_span": None,
    }
    clauses = _split_clauses(text)
    if not clauses:
        return miss
    hit, fallback = _parse_clause(text, clauses, templates, now)
    if hit:
        return hit
    if fallback:
        return fallback
    return _parse_trailing(text, clauses, templates, now) or miss


def strip_phrases(text: str, templates: Sequence[str] = (DEFAULT_TEMPLATE,), now: Optional[datetime.datetime] = None) -> str:
    """TEXT without its start words, for a reader that quotes a note (idea-start S5): each clause that is one, wherever
    it stands, and a trailing one at the text's end, as capture cuts it. One whose time does not parse stays, as capture
    leaves it: a longer tail is the idea itself, not a time. A time is read over a comma, and into the
    next sentence or line only when the words before the break name none: "Cast off: now", never "now. Morning"."""
    now = now or datetime.datetime.now().replace(second=0, microsecond=0)
    heads = [h for h in map(_template_head, templates) if h]

    def is_start(lo: int, hi: int) -> bool:
        toks = _toks(text[lo:hi])
        return any(toks[:len(h)] == h and 0 < len(toks) - len(h) <= MAX_WHEN and when(toks[len(h):], now) is not None for h in heads)

    def dotted(lo: int, hi: int) -> bool:   # the dot of "7.30", a clause break to capture, no end of a sentence
        return text[lo:hi] == "." and text[lo - 1].isdigit() and text[hi].isdigit()

    def joined(i: int, n: int) -> bool:
        lo, hi = clauses[i][0], clauses[i][1]
        # a heading is the note's title: "# Cast off" never takes its time from the text below it, "# Cast off: now" has its own
        below = i + 1 < len(clauses) and re.search(r"[\r\n]", text[hi:clauses[i + 1][0]])
        title = text[max(text.rfind(c, 0, hi) for c in "\r\n") + 1:hi].lstrip().startswith("#")
        bare = _toks(text[lo:hi]) in heads and not (below and title)
        return not any(_has_hard_break(text, clauses, k, k + 1) and not dotted(clauses[k][1], clauses[k + 1][0])
                       for k in range(i + bare, i + n - 1))

    # a marker filing left (`[redacted: work · r7f3ak]`) parts clauses as a line's end does: its own colon opens none
    marked = MARKER_RE.sub(lambda m: "\n" * len(m[0]), text)
    clauses, kept, pos, i = _split_clauses(marked), [], 0, 0
    while i < len(clauses):
        lo = clauses[i][0]
        span = next((n for n in (3, 2, 1) if i + n <= len(clauses) and joined(i, n)
                     and is_start(lo, clauses[i + n - 1][1])), 0)
        if span:
            hi = clauses[i + span - 1][1]
            while hi < len(text) and text[hi] in STRIP_CHARS and text[hi] not in "\r\n":
                hi += 1
            while text[lo].isspace():   # a clause is never blank
                lo += 1
            kept.append(text[pos:lo])
            pos = hi
        i += span or 1
    out = "".join(kept) + text[pos:]
    hit = parse(out, templates, now)
    return hit["rest"] if hit["strength"] == "trailing" else out.strip()


def valid_road(road: Any) -> Optional[str]:
    """Normalised capture road token, or None when invalid."""
    if not isinstance(road, str):
        return None
    norm = road.strip().lower()
    return norm if ROAD_RE.fullmatch(norm) else None


def is_normalized_when(raw: Any) -> bool:
    """True when RAW is one of the normalised `<when>` values (`now`, `reset`, `reset+N`, or `YYYY-MM-DD HH:MM`)."""
    if not isinstance(raw, str):
        return False
    s = raw.strip()
    if s in ("now", "reset"):
        return True
    m = re.fullmatch(r"reset\+(\d+)", s)
    if m:
        return int(m.group(1)) > 0
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", s):
        try:
            datetime.datetime.strptime(s, "%Y-%m-%d %H:%M")
            return True
        except ValueError:
            return False
    return False


def _valid_stamp_when(raw: Any) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s or "\n" in raw or "\r" in raw:
        return None
    return s if (s == "unparsed" or is_normalized_when(s)) else None


def format_stamp(when_val: str, strength: str, mode: str, road: str) -> str:
    """Single-line JSON for a note's `start:` front matter (valid YAML flow mapping)."""
    norm_when = _valid_stamp_when(when_val)
    if not norm_when:
        raise ValueError(f"invalid start when value: {when_val!r}")
    if strength not in STRENGTHS:
        raise ValueError(f"invalid start strength: {strength!r}")
    if mode not in MODES:
        raise ValueError(f"invalid start mode: {mode!r}")
    norm_road = valid_road(road)
    if not norm_road:
        raise ValueError(f"invalid start road: {road!r}")
    return json.dumps(
        {"when": norm_when, "strength": strength, "mode": mode, "road": norm_road},
        ensure_ascii=False,
    )


def parse_stamp(raw: Any) -> Optional[Dict[str, str]]:
    """Parse a note's `start:` front matter value into {when, strength, mode, road}, or None."""
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            return None
    elif isinstance(raw, dict):
        data = raw
    else:
        return None
    if not isinstance(data, dict):
        return None
    w, strength, mode, road = data.get("when"), data.get("strength"), data.get("mode"), data.get("road")
    norm_when = _valid_stamp_when(w)
    norm_road = valid_road(road)
    if not norm_when or strength not in STRENGTHS or mode not in MODES or not norm_road:
        return None
    return {"when": norm_when, "strength": strength, "mode": mode, "road": norm_road}


# ---- `sparks drop` sidecar & capture helpers -------------------------------------------------

TYPED_ON = {"host": re.compile(r"[a-z0-9][a-z0-9-]{0,62}"), "path_sha256": re.compile(r"[0-9a-f]{64}")}


def drop_meta_path(path: Path) -> Path:
    """Dot-file sidecar written beside a `sparks drop` inbox file before the file is renamed in."""
    return path.with_name(f".{path.name}.drop.json")


def cleanup_drop_meta(path: Path) -> bool:
    """Remove a drop sidecar if present; returns True when absent or removed."""
    mp = drop_meta_path(path)
    if not os.path.lexists(mp):
        return True
    try:
        mp.unlink()
        return True
    except OSError:
        return False


def read_drop_meta(path: Path) -> Optional[Dict[str, Optional[str]]]:
    """{'source': road, 'start': when or None} for a `sparks drop` file, or None when absent. An editor's drop adds
    `host` and `path_sha256` (typed_on) where both read; they are a hint, so any other shape is left out, never refused.

    An unreadable, symlinked or malformed sidecar fails closed to road `unattended` with no start.
    """
    mp = drop_meta_path(path)
    if not os.path.lexists(mp):
        return None
    if os.path.islink(mp):
        return {"source": "unattended", "start": None}
    try:
        data = json.loads(mp.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {"source": "unattended", "start": None}
    if not isinstance(data, dict):
        return {"source": "unattended", "start": None}
    road = valid_road(data.get("source"))
    if not road:
        return {"source": "unattended", "start": None}
    raw_start = data.get("start")
    if raw_start is not None:
        if not isinstance(raw_start, str) or re.search(r"[\x00-\x1f\x7f]", raw_start) or not is_normalized_when(raw_start):
            return {"source": "unattended", "start": None}
        raw_start = raw_start.strip()
    hint = {k: data.get(k) for k in TYPED_ON}
    typed = road == "editor" and all(isinstance(hint[k], str) and shape.fullmatch(hint[k]) for k, shape in TYPED_ON.items())
    return {"source": road, "start": raw_start, **(hint if typed else {})}


def typed_on(road: str, host: Optional[str], dest: Path) -> Dict[str, str]:
    """Where an editor's words were typed, for its drop's sidecar: HOST, and the digest of DEST as this login resolves it
    (helm's proof holds the same). It says where to ask for the proof and proves nothing. No other road names a host."""
    if road != "editor" or not host or not TYPED_ON["host"].fullmatch(host):
        return {}
    try:
        return {"host": host, "path_sha256": hashlib.sha256(str(dest.resolve()).encode("utf-8", "surrogatepass")).hexdigest()}
    except (OSError, RuntimeError):
        return {}


def capture_road(drop_meta: Optional[Dict[str, Optional[str]]], starts_opted_in: bool) -> str:
    """The capture road stamped on `start:`: `--source` for a drop, `memo` only for an inbox
    whose config says `"starts": true`, `inbox` for an unopted inbox, `unattended` on fallback."""
    if drop_meta is None:
        return "memo" if starts_opted_in else "inbox"
    road = drop_meta.get("source") or "unattended"
    if road == "memo" and not starts_opted_in:
        return "inbox"
    return road


def _resolve_drop_target(
    config_path: Path, cfg: Dict[str, Any], config_override: Optional[str] = None
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Resolve the inbox config `sparks drop` writes into, returning `(target, err)`."""
    if config_override is None and os.environ.get("SPARKS_IN"):
        if cfg.get("in") is None:
            return None, f"no inbox configured ({config_path})"
        return {
            "inbox": cfg["in"], "split": bool(cfg.get("split")), "written": bool(cfg.get("written")),
            "starts": bool(cfg.get("starts")), "drop": False,
        }, None
    if config_override is not None:
        if not config_override.strip() or "\0" in config_override:
            return None, "invalid --config path"
        override_path = Path(config_override).expanduser()
        todo = [override_path]
    else:
        override_path = None
        todo = [config_path] + ([] if os.environ.get("SPARKS_CONFIG") else [config_path.parent / "sextant.json"])
    seen, entries, errors = set(), [], []
    while todo:
        c = todo.pop(0)
        try:
            key = c.resolve()
        except (OSError, RuntimeError):
            key = c
        if key in seen:
            continue
        seen.add(key)
        try:
            data = json.loads(c.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as exc:
            errors.append(f"{c}: {exc}")
            data = None
        if not isinstance(data, dict):
            continue
        raw_inbox = data.get("inbox")
        if isinstance(raw_inbox, str) and raw_inbox.strip() and "\0" not in raw_inbox:
            is_root = config_override is None and c == config_path
            if is_root:
                split = (os.environ.get("SPARKS_SPLIT") or data.get("split") or "") == "topics"
                written = not split and os.environ.get("SPARKS_WRITTEN", "1" if data.get("written") is True else "0") == "1"
            else:
                split = data.get("split") == "topics"
                written = not split and data.get("written") is True
            entries.append({
                "inbox": Path(raw_inbox).expanduser(), "split": split, "written": written,
                "starts": data.get("starts") is True, "drop": data.get("drop") is True,
            })
        also = data.get("also")
        # A named --config is exact: its `also` list is not walked, so it never writes another config's inbox.
        if isinstance(also, list) and override_path is None:
            todo += [(key.parent / os.path.expanduser(a)) for a in also if isinstance(a, str) and a.strip() and "\0" not in a]
    for pred in (lambda e: e["drop"], lambda e: e["split"] and e["starts"], lambda e: e["split"], lambda e: True):
        hit = next((e for e in entries if pred(e)), None)
        if hit is not None:
            return hit, None
    if override_path is not None and errors:
        return None, f"cannot read config {errors[0]}"
    return None, f"no inbox configured ({config_override or config_path})"


def drop_target(config_path: Path, cfg: Dict[str, Any], config_override: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Resolve the inbox config `sparks drop` writes into.

    Priority: explicit --config (that file alone, its `also` not walked) / SPARKS_IN, then reachable configs (`CONFIG`, `sextant.json`
    beside it when SPARKS_CONFIG is unset, and every `also`): `"drop": true`, else topic-split
    with `"starts": true`, else first topic-split, else root inbox.
    """
    target, _ = _resolve_drop_target(config_path, cfg, config_override=config_override)
    return target


def _take_opt(args: Sequence[str], i: int, name: str) -> Tuple[Optional[str], int, Optional[str]]:
    a = args[i]
    if a.startswith(name + "="):
        return a.split("=", 1)[1], i + 1, None
    if i + 1 < len(args):
        return args[i + 1], i + 2, None
    return None, i + 1, f"{name} takes a value"


def parse_drop_args(args: Sequence[str]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Parse `sparks drop` arguments; returns (opts_dict, None) or (None, error_msg)."""
    text_seen, text_val = False, None
    vals: Dict[str, Optional[str]] = {"--audio": None, "--source": None, "--start": None, "--config": None}
    dry, as_json, i = False, False, 0
    while i < len(args):
        a = args[i]
        if a in ("-h", "--help"):
            return {"help": True}, None
        if a == "--text" or a.startswith("--text="):
            if text_seen:
                return None, "--text given twice"
            text_seen = True
            if a.startswith("--text="):
                text_val, i = a.split("=", 1)[1], i + 1
            elif i + 1 < len(args) and args[i + 1] not in DROP_FLAGS and not args[i + 1].startswith(DROP_VALUED):
                text_val, i = args[i + 1], i + 2
            else:
                text_val, i = "-", i + 1
        elif a in ("--dry-run", "--json"):
            if a == "--dry-run":
                dry = True
            else:
                as_json = True
            i += 1
        else:
            flag = next((k for k in vals if a == k or a.startswith(k + "=")), None)
            if not flag:
                return None, f"unknown argument {a!r}"
            if vals[flag] is not None:
                return None, f"{flag} given twice"
            val, i, err = _take_opt(args, i, flag)
            if err:
                return None, err
            vals[flag] = val
    if text_seen == (vals["--audio"] is not None):
        return None, "give exactly one of --text or --audio"
    return {
        "is_text": text_seen, "text": text_val, "audio": vals["--audio"],
        "source": vals["--source"], "start": vals["--start"], "config": vals["--config"],
        "dry": dry, "json": as_json,
    }, None


def _validate_drop_payload(opts: Dict[str, Any], audio_exts: Sequence[str]) -> Tuple[Optional[str], Optional[Path], Optional[str], Optional[str], int]:
    if opts["is_text"]:
        if opts["text"] == "-":
            try:
                text = sys.stdin.read()
            except UnicodeDecodeError:
                return None, None, None, "sparks drop: stdin is not valid UTF-8", 2
        else:
            text = opts["text"]
        if not text or not text.strip():
            return None, None, None, "sparks drop: empty text", 2
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            return None, None, None, "sparks drop: text is not valid UTF-8", 2
        return text, None, ".txt", None, 0
    if "\0" in opts["audio"]:
        return None, None, None, "sparks drop: invalid audio path", 2
    audio_src = Path(opts["audio"]).expanduser()
    if not audio_src.is_file():
        return None, None, None, f"sparks drop: audio file not found: {audio_src}", 2
    suffix = audio_src.suffix.lower()
    if suffix not in audio_exts:
        return None, None, None, f"sparks drop: unsupported audio type {suffix or '(none)'!r}", 2
    try:
        if audio_src.stat().st_size == 0:
            return None, None, None, f"sparks drop: empty audio file: {audio_src}", 2
    except OSError as exc:
        return None, None, None, f"sparks drop: cannot read {audio_src}: {exc}", 1
    return None, audio_src, suffix, None, 0


def _write_drop_atomic(
    inbox: Path,
    name: str,
    payload_text: Optional[str],
    audio_src: Optional[Path],
    meta_obj: Dict[str, Any],
) -> Optional[str]:
    """Write payload and sidecar as dot-files and atomically rename them into INBOX; returns error or None."""
    dest, meta_dest = inbox / name, drop_meta_path(inbox / name)
    part, meta_part = inbox / f".{name}.part", inbox / f".{name}.drop.json.part"
    try:
        if payload_text is not None:
            part.write_text(payload_text if payload_text.endswith("\n") else payload_text + "\n", encoding="utf-8")
        else:
            shutil.copyfile(audio_src, part)
        meta_part.write_text(json.dumps(meta_obj, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(meta_part, meta_dest)
        os.replace(part, dest)
    except (OSError, UnicodeEncodeError) as exc:
        for p in (part, meta_part, meta_dest):
            if os.path.lexists(p):
                try:
                    p.unlink()
                except OSError as rm_exc:
                    print(f"sparks drop: cleanup failed for {p.name}: {rm_exc}", file=sys.stderr)
        return f"sparks drop: write failed: {exc}"
    return None


def run_drop(
    args: Sequence[str],
    config_path: Path,
    cfg: Dict[str, Any],
    audio_exts: Sequence[str],
    unattended: Optional[str],
    host: Optional[Callable[[], str]] = None,
) -> int:
    """Execute `sparks drop`: atomic dot-file + sidecar + rename into the ideas inbox. HOST answers this one's name; an editor's text alone asks."""
    opts, err = parse_drop_args(args)
    if err:
        print(f"sparks drop: {err}\n{DROP_USAGE}", file=sys.stderr)
        return 2
    if opts.get("help"):
        print(DROP_USAGE)
        return 0
    road = "cli"
    if opts["source"] is not None:
        road = valid_road(opts["source"]) or ""
        if not road:
            print(f"sparks drop: invalid --source {opts['source']!r}", file=sys.stderr)
            return 2
    if unattended:
        road = "unattended"
    now = datetime.datetime.now().replace(second=0, microsecond=0)
    norm_start = parse_when(opts["start"], now=now) if opts["start"] is not None else None
    if opts["start"] is not None and norm_start is None:
        print(f"sparks drop: unrecognized --start time {opts['start']!r}", file=sys.stderr)
        return 2
    target, t_err = _resolve_drop_target(config_path, cfg, config_override=opts["config"])
    if target is None:
        print(f"sparks drop: {t_err}", file=sys.stderr)
        return 2
    inbox = target["inbox"]
    if opts["is_text"] and not (target["split"] or target["written"]):
        print(f"sparks drop: refused — inbox at {inbox} reads audio only (no split, no \"written\": true)", file=sys.stderr)
        return 2
    if road == "memo" and not target["starts"]:
        print("sparks drop: --source memo requires \"starts\": true in the inbox config", file=sys.stderr)
        return 2
    if not inbox.is_dir():
        print(f"sparks drop: no inbox at {inbox}", file=sys.stderr)
        return 2
    payload_text, audio_src, suffix, p_err, p_rc = _validate_drop_payload(opts, audio_exts)
    if p_err:
        print(p_err, file=sys.stderr)
        return p_rc
    name = f"{datetime.datetime.now():%Y-%m-%d-%H%M%S}-drop-{secrets.token_hex(4)}{suffix}"
    dest = inbox / name
    meta_obj = {"source": road, **({"start": norm_start} if norm_start else {}), **(typed_on(road, host(), dest) if host and road == "editor" and opts["is_text"] else {})}
    if opts["dry"]:
        if opts["json"]:
            print(json.dumps({"path": str(dest), "kind": "text" if opts["is_text"] else "audio",
                              "source": road, "start": norm_start, "dry_run": True}, ensure_ascii=False))
        else:
            print(f"would drop {dest} (source={road}{f', start={norm_start}' if norm_start else ''})")
        return 0
    w_err = _write_drop_atomic(inbox, name, payload_text, audio_src, meta_obj)
    if w_err:
        print(w_err, file=sys.stderr)
        return 1
    if opts["json"]:
        print(json.dumps({"path": str(dest), "kind": "text" if opts["is_text"] else "audio",
                          "source": road, "start": norm_start}, ensure_ascii=False))
    else:
        print(dest)
    return 0


def main(argv: Sequence[str]) -> None:
    tpls: List[str] = []
    now: Optional[datetime.datetime] = None
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--template":
            if not args:
                sys.exit("startword: --template requires a value")
            try:
                tpls.append(validate_template(args.pop(0)))
            except ValueError as exc:
                print(f"startword: {exc}", file=sys.stderr)
                sys.exit(2)
        elif a == "--now":
            if not args:
                sys.exit("startword: --now requires YYYY-MM-DD HH:MM")
            try:
                now = datetime.datetime.strptime(args.pop(0), "%Y-%m-%d %H:%M")
            except ValueError as exc:
                print(f"startword: {exc}", file=sys.stderr)
                sys.exit(2)
        else:
            print("usage: startword.py [--template T]... [--now 'YYYY-MM-DD HH:MM'] < words", file=sys.stderr)
            sys.exit(2)
    out = parse(sys.stdin.read(), tuple(tpls) or (DEFAULT_TEMPLATE,), now)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
