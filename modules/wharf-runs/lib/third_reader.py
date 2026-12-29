"""Third blind reader (Antigravity Neon xhigh) shared constants and receipt helpers."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

LIMIT_KEY = "wharf-runs/third-reader"
DEFAULT_LIMIT = 30
LIMIT_MAX = 1000
DEFAULT_MODEL = "gemini-4-neon-xhigh"
DEFAULT_EFFORT = "xhigh"
DEFAULT_TIMEOUT = 1500
THIRD_ROLE = "third-reader"
PROMPT_ROLE = "code-review"
THIRD_CLI = "antigravity"
# the states of a third reader that was never started; any other round it did not run on is a failed attempt
NOT_STARTED = frozenset("off skipped cap no-room failing unsent refused".split())
EFFORT_SUFFIX_RE = re.compile(r"-(low|medium|high|xhigh|max)$", re.I)
_NAME = r"(?<![a-z0-9])(?:third[-_]reader|antigravity|agy)(?![a-z0-9])"
NAMED_RE = re.compile(_NAME, re.I)
# a whole note that the third reader did not run (`no third-reader`, `third-reader (skipped)`, S3's own states), its
# name in it; words past the state (`none found`) are no such note
_NOT_RUN = (r"(?:was\s+|is\s+)?(?:skipped|off|omitted|none|not run|did not run|unavailable|cap|no-room|failing|unsent|refused"
            r"|timeout|failed|off-format)")
NOT_RUN_RE = re.compile(r"\b(?:no|not|without)\s+(?:an?\s+|the\s+)?%s|%s\s*[(\[]\s*(?:%s\s+)?%s\s*(?:[:;,][^()\[\]]*)?[)\]]"
                        r"|%s[\s:]+%s(?=\s*(?:[()\[\]+;,/&]|and\b|$))" % (_NAME, _NAME, _NAME, _NOT_RUN, _NAME, _NOT_RUN), re.I)
# a Claude reader's label, and what may stand before the third reader's name in its bracket for that name to be who read
CLAUDE_LEAD_RE = re.compile(r"(?:reviewer|code[-_]review(?:er)?)\b[^()\[\]]*[(\[]([^()\[\]]*)$", re.I)
READ_BY = frozenset("by via on through using from to as".split())
READER_WORDS = frozenset("council vendor gemini neon claude opus sonnet haiku fable xhigh high medium low max run ran".split())
EFFORT_LEAD_RE = re.compile(r"\s*(?:xhigh|high|medium|low|max)\b", re.I)
REVIEW_WORD_RE = re.compile(r"review|verif|codex|" + _NAME, re.I)
WRAPPED_RE = re.compile(r"([^()\[\]]*)[(\[](.*)[)\]]\s*", re.S)
PART_RE = re.compile(r"[(\[]|[)\]]|\s*(?:[+;/&]|\band\b)\s*", re.I)


def _utf8(text: str) -> str:
    """TEXT with a lone surrogate replaced: the fleet push encodes a log row as UTF-8 and drops one it cannot."""
    return text.encode("utf-8", "replace").decode("utf-8")


def _clean_why(text: Any) -> Optional[str]:
    if not text:
        return None
    cleaned = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", _utf8(str(text))).split())
    return cleaned[:240] if cleaned else None


def _nonempty_str(val: Any, default: str) -> str:
    return _utf8(val.strip()) if isinstance(val, str) and val.strip() else default


def _finite_float(val: Any) -> Optional[float]:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def _effort_from_model(model: Optional[str], explicit: Any = None) -> str:
    if isinstance(explicit, str) and explicit.strip():
        return _utf8(explicit.strip().lower())
    if isinstance(model, str):
        m = EFFORT_SUFFIX_RE.search(model.strip())
        if m:
            return m.group(1).lower()
    return DEFAULT_EFFORT


def _clean_tokens(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    return {_utf8(k): v for k, v in raw.items() if isinstance(k, str) and _finite_float(v) is not None}


def parse_receipt(path: Optional[str]) -> Optional[Dict[str, Any]]:
    """Read a third-reader receipt file written by `build-review third-reader --out`, or None."""
    if not path:
        return None
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or "ran" not in data:
        return None
    return data


def sanitize_meta(meta: Any, findings: Optional[int] = None) -> Dict[str, Any]:
    """Safe-to-log third-reader metadata (no report path, no finding prose, finite-safe numbers)."""
    d = meta if isinstance(meta, dict) else {}
    ran = d.get("ran") is True
    secs_f = _finite_float(d.get("seconds"))
    secs_val = round(secs_f, 1) if secs_f is not None else None
    model = _nonempty_str(d.get("observed_model"), "") or _nonempty_str(d.get("model"), DEFAULT_MODEL)
    out: Dict[str, Any] = {
        "ran": ran,
        "state": _nonempty_str(d.get("state"), "ok" if ran else "failed"),
        "why": _clean_why(d.get("why")),
        "role": THIRD_ROLE,
        "prompt_role": _nonempty_str(d.get("prompt_role"), PROMPT_ROLE),
        "cli": _nonempty_str(d.get("cli"), THIRD_CLI),
        "model": model,
        "effort": _effort_from_model(model, d.get("effort")),
        "seconds": secs_val,
        "tokens": _clean_tokens(d.get("tokens")),
    }
    if findings is not None and not isinstance(findings, bool) \
            and _finite_float(findings) is not None and findings >= 0:
        out["findings"] = int(findings)
    elif isinstance(d.get("findings"), int) and not isinstance(d.get("findings"), bool) \
            and _finite_float(d.get("findings")) is not None and d["findings"] >= 0:
        out["findings"] = d["findings"]
    return out


def _parts(text: str) -> List[str]:
    """TEXT cut at `+ ; / &` and `and`, never inside a bracket."""
    out, depth, start = [], 0, 0
    for m in PART_RE.finditer(text):
        if m.group(0) in ("(", "["):
            depth += 1
        elif m.group(0) in (")", "]"):
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(text[start:m.start()])
            start = m.end()
    return [p.strip() for p in out + [text[start:]] if p.strip()]


def _rejoined(labels: List[str]) -> List[str]:
    """LABELS with a bracket the caller's comma cut opened put together again, where it holds the third reader's name."""
    out, i = [], 0
    while i < len(labels):
        whole, j = labels[i], i + 1
        while j < len(labels) and _left_open(whole):
            whole, j = whole + ", " + labels[j], j + 1
        if j > i + 1 and not _left_open(whole) and NAMED_RE.search(whole):
            out.append(whole)
            i = j
        else:
            out.append(labels[i])
            i += 1
    return out


def _left_open(text: str) -> bool:
    depth = 0
    for ch in text:
        depth = depth + 1 if ch in "([" else max(0, depth - 1) if ch in ")]" else depth
    return depth > 0


def split_labels(labels: Any, wrapped: bool = True) -> Tuple[List[str], List[str]]:
    """A round's --reviewers LABELS as (what is left without the third reader, the parts that name it).

    A label that never names it is handed back whole, so its reading is no business of this file. A Claude reader's name
    beside it in one part (`code-reviewer (antigravity)`) goes with it; a verifier's label, a remark on it (`reviewer
    (agrees with third-reader)`) and a note that it did not run do not; its name before a colon takes the whole label,
    unless an effort follows (`antigravity:xhigh + ...`)."""
    kept, third = [], []
    for raw in _rejoined([x for x in labels or () if isinstance(x, str) and x.strip()]):
        if not NAMED_RE.search(raw):
            kept.append(raw)
            continue
        text = re.sub(r"[(\[]\s*[)\]]", " ", NOT_RUN_RE.sub(" ", " ".join(raw.split()))).strip()
        if re.match(r"codex\b", text, re.I):
            kept.append(text)
            third.extend([text] if NAMED_RE.search(text) else [])
            continue
        head, colon, tail = text.partition(":")
        if colon and NAMED_RE.match(head) and not EFFORT_LEAD_RE.match(tail) and len(_parts(head)) == 1:
            third.append(text)
            continue
        for part in _parts(text):
            name = NAMED_RE.search(part)
            wrap = WRAPPED_RE.fullmatch(part) if wrapped else None
            claude = CLAUDE_LEAD_RE.match(part[:name.start()]) if name else None
            words = re.findall(r"[a-z0-9]+", claude.group(1).lower()) if claude else []
            if words and words[-1] not in READ_BY and not READER_WORDS.issuperset(words):
                kept.append(NAMED_RE.sub(" ", part))   # a remark that names it: the label is still the Claude reader's
            elif name is None or "verif" in part[:name.start()].lower():
                kept.append(part)
            elif wrap and not REVIEW_WORD_RE.search(wrap.group(1)):
                more = split_labels(_parts(wrap.group(2)), wrapped=False)
                kept.extend(more[0])
                third.extend(more[1])
            else:
                third.append(part)
    return kept, third


def round_ran(rnd: Any) -> bool:
    """Single canonical predicate: did the third blind reader run on round record RND?"""
    tr = rnd.get("third_reader") if isinstance(rnd, dict) else None
    return isinstance(tr, dict) and tr.get("ran") is True


def round_started(rnd: Any) -> bool:
    """Whether a third reader was started on round record RND, ran or not: its turn cost the build its time."""
    tr = rnd.get("third_reader") if isinstance(rnd, dict) else None
    return isinstance(tr, dict) and (tr.get("ran") is True or tr.get("state") not in NOT_STARTED)


def limit_read(common: Any) -> Tuple[int, Optional[str]]:
    """(the rounds the trial takes over the fleet, why the value does not read): LIMIT_KEY through COMMON's config_read,
    DEFAULT_LIMIT with no file, and 0, the trial off, for anything but a whole number from 0 to LIMIT_MAX."""
    try:
        rows, why = common.config_read(LIMIT_KEY)
    except Exception as e:  # noqa: BLE001  # cq: broad-except no core, or one that will not read the key, is off
        return 0, "does not read (%s)" % type(e).__name__
    if why:
        return 0, str(why)
    if rows is None:
        if os.path.lexists(Path(common.CONFIG) / LIMIT_KEY):   # the core reads a link to nothing as no file
            return 0, "is a link to nothing"
        return DEFAULT_LIMIT, None
    words = re.split("[#(]", " ".join(rows), maxsplit=1)[0].split()
    if len(words) == 1 and re.fullmatch(r"[0-9]{1,4}", words[0]) and int(words[0]) <= LIMIT_MAX:
        return int(words[0]), None
    return 0, "is no whole number from 0 to %d" % LIMIT_MAX
