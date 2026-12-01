"""Shared value grammar for live limits. No config reads at import time; Python 3.9."""
import re
from typing import Optional


BANDS = ("docs", "lt100", "lt300", "lt1000", "ge1000")
PROJECT = re.compile(r"^(?:\*|[a-z0-9][a-z0-9._-]*)$")


def is_banded(text: str) -> bool:
    """Whether TEXT names a size band (`ge1000=3`), as against a scalar every band reads."""
    return any(p.partition("=")[0].strip() in BANDS for p in (text or "").split(","))


def band_values(text: str) -> dict:
    """A scalar serves every band; omitted bands inherit the next larger explicit band.

    No largest word means an omitted trailing band cannot be resolved. Structured values
    with other field names belong to their reader, not to this grammar.
    """
    parts = text.split(",")
    if not is_banded(text):
        return dict.fromkeys(BANDS, text)
    words = {}
    for part in parts:
        name, eq, value = part.strip().partition("=")
        name, value = name.strip(), value.strip()
        if not eq or name not in BANDS or not value or name in words:
            raise ValueError("a banded value names each of docs, lt100, lt300, lt1000, ge1000 at most once")
        words[name] = value
    out, word = {}, None
    for name in reversed(BANDS):
        word = words.get(name, word)
        if word is None:
            raise ValueError("a banded value needs ge1000 for the bands left out")
        out[name] = word
    return out


def band_value(text: str, band: str) -> str:
    if band not in BANDS:
        raise ValueError("unknown size band: %s" % band)
    return band_values(text)[band]


def project_value(entries: list, project: str, default: Optional[str] = None) -> Optional[str]:
    """Select from common.config_read_project's entries: own line, then *:, then the file default.

    Callers pass the entries `common.config_read_project(key)` gives (a raw config_entries read splits a bare value
    into one entry a token, of which this keeps the first: the S5 build review); an explicit project line in the
    base therefore still outranks a live wildcard. A malformed selected value is the
    reader's refusal, never a reason to silently fall back to a wider word.
    A value no word stands before is `*:` (overhead-roi S5): a line written while the key
    was `plain`, such as a live round cap of 2, keeps serving every project after the key
    takes the project shape, rather than giving way to the file default.
    """
    for want in (project.lower(), "*"):
        for name, value in entries:
            if (name or "*") == want:
                return value
    return default


def check_bounds(text: str, bounds: str) -> None:
    """Check simple numeric/enum declarations, per band where stated.

    Detailed field bounds remain the declaring reader's code and trial read. This
    helper never interprets those descriptions as permission to skip the trial.
    """
    values = band_values(text)
    banded = is_banded(text)
    rule = bounds.split(";", 1)[0].strip()
    if rule.endswith(" per band"):
        rule = rule[:-9].strip()
    numeric = re.fullmatch(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)", rule)
    enum = rule.split("|") if re.fullmatch(r"[a-z0-9-]+(?:\|[a-z0-9-]+)+", rule) else None
    for band, value in values.items():
        said = "%s=%s" % (band, value) if banded else value   # a scalar's refusal names no band it never typed
        if numeric:
            low, high = map(float, numeric.groups())
            try:
                valid = low <= float(value) <= high
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("%s outside bounds %s" % (said, rule))
        # the readers lower-case an enum word (build-review's narrow, bar and cap-action modes)
        if enum and value.lower() not in enum:
            raise ValueError("%s outside bounds %s" % (said, rule))
        if not banded:
            continue   # a per-band clause judges a banded value; a scalar is its reader's whole value
        docs = re.search(r"\bdocs (\d+)-(\d+)\b", bounds)
        if docs and band == "docs":
            low, high = map(float, docs.groups())
            try:
                valid = low <= float(value) <= high
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("docs outside bounds %s" % docs.group(0))
        if "any band holding code at least 1" in bounds and band != "docs":
            try:
                valid = float(value) >= 1
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("a band holding code needs at least 1")
