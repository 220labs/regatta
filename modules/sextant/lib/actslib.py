"""What `sparks acts` reads out of one note: its day, its open promises and its name on every Mac. No config, no fence:
sparks judges those before it hands a path here."""
import re

DAY_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def note_day(p, fm=None):
    """A note's day: its name's date prefix (sparks files `<yyyy-mm-dd>-<slug>.md`), else its front matter's
    `date:`, else "" — never fresh. Never the mtime: a fresh clone or a checkout dates every old note today
    (S6's landing review)."""
    m = DAY_PREFIX_RE.match(p.name) or DAY_PREFIX_RE.match(str((fm or {}).get("date") or ""))
    return m.group(1) if m else ""


def promise_lines(text, owner=""):
    """[(line number, the promise without its owner)]: the open promises of the `## Promises` section that
    the owner made. navigate writes each as `- <owner>: <what>` (its notes prompt); a `[me]` line counts as
    the owner's too. Only the line's own owner, its first word, counts: a `[them]` line that mentions
    `[me]` is theirs. A ticked `- [x]` line is kept, not fresh. A note's `## Asks` is never read: an ask is a
    question (routed comments judge, section 4). A promise in prose outside `## Promises` is never read, on purpose:
    finding one there takes a model, and this call has none (meeting-recordings S4). A note with an `## Actions`
    section gives none at all: each of its actions has a card of its own."""
    if re.search(r"^##\s+Actions\s*$", text, re.M):
        return []
    who = r"\[me\]|me" + ("|" + re.escape(owner) if owner else "")
    rx = re.compile(r"^\s*[-*+]\s+(?:\[([ xX])\]\s+)?\**(?:\[me\]\**\s*:?|(?:%s)\**\s*:)\**\s+(\S.*)$" % who, re.I)
    out, inside = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if re.match(r"^##\s", line):
            inside = bool(re.match(r"^##\s+Promises\s*$", line))
            continue
        m = rx.match(line) if inside else None
        if m and (m.group(1) or " ").strip().lower() != "x":
            out.append((n, " ".join(m.group(2).split())))
    return out


def stable_rel(p):
    """The note's path as every Mac reads it alike: `<repo folder>/<path in it>` inside a git checkout,
    else `<folder>/<file>` — an id hashed from the absolute path differed per host (S6's landing review)."""
    for d in p.parents:
        if (d / ".git").exists():
            return "%s/%s" % (d.name, p.relative_to(d))
    return "%s/%s" % (p.parent.name, p.name)
