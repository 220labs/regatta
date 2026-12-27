"""ops_prune: what shows that an open bug is over, for `ops bound`'s prune (docs/ops-prune-2026-12-26.md).

These readers return facts and write nothing: `Pass` in ops_bound.py decides, previews and closes. A recurring bug (S13)
is over once its key was quiet for QUIET seconds, by S13's own table and its openings not drained yet, with no clone and
no model. What does not read is Unread: it proves nothing, and the bug is asked about again on the next pass.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any, Iterator, Optional
from urllib.parse import quote

import issue_classes
import ops_land

QUIET = 604800   # s without an opening, a sighting or a reopening after which a recurring bug's key is quiet
HEAD_RE = re.compile(r"^Recurring (\S+) outage: `([^\n`]+)`", re.M)   # ops_s13's _recur_body
KEY_RE = re.compile(r"^- key: `([^\n`]+)`[ \t]*$", re.M)


class Unread(Exception):
    """A proof that did not read: a row of its own, no failed write, and nothing kept of it."""


def body_key(body: Any) -> Optional[str]:
    """The S13 key of the one class and subject a recurring bug's BODY names, or None."""
    text = str(body or "").replace("\r\n", "\n")
    heads, subjects = set(HEAD_RE.findall(text)), set(KEY_RE.findall(text))
    if len(heads) != 1 or subjects != {s for _, s in heads}:
        return None
    return issue_classes.key_sha(*heads.pop())


def stamp(t: Any) -> int:
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not 0 < t < 1e11:
        raise ValueError("a time that is none")
    return int(t)


def undrained(path: Path, table: dict, out: dict) -> None:
    """Puts the newest opening of each key in the pending or take file PATH into OUT, by S13's own rules."""
    for ln in path.read_text(encoding="utf-8").split("\n"):
        if ln.strip():
            row = json.loads(ln)
            issue = row["issue"]
            if issue_classes.recur_eligible(issue["title"], issue.get("labels"), table):
                sha = issue_classes.recur_key(issue["title"], table)[2]
                out[sha] = max(stamp(row["ts"]), out.get(sha, 0))


def intake_of(o: Any, logkey: str) -> dict:
    """The intake's own entry of the logbook, LOGKEY; refused where its last read of it failed."""
    entry = (ops_land.read_whole(o, o.intake_state_file()).get("repos") or {}).get(logkey) or {}
    if not entry.get("since") or entry.get("skip"):
        raise o.Refused("the last intake did not read the logbook")
    return entry


def recur_state(o: Any, logkey: str) -> "tuple[dict, dict, int]":
    """(S13's table by key, {key: its newest opening not drained yet}, when the intake's cursor began or 0: the openings
    before it, after a lost state file, reached no one). The pending file is read first, then the takes, then
    the table, the order a drain moves an opening in, so one that runs meanwhile hides none: its take is gone, or read.
    Unread too while the last intake of the logbook, LOGKEY, failed: an opening it missed is in none of them."""
    path, late = o.ops_s13.recur_pending_file(o), {}
    try:
        entry = intake_of(o, logkey)
        began = stamp(entry["began"]) if entry.get("began") else 0
        table = issue_classes.load_table()
        try:
            undrained(path, table, late)
        except FileNotFoundError:
            pass   # nothing waits
        for take in sorted(path.parent.glob(path.name + ".take-*")):
            undrained(take, table, late)
        st = ops_land.read_whole(o, o.ops_s13.recur_state_file(o))
        keys = st["keys"] if st else {}   # no table yet: no key is known, and none is quiet
        if not isinstance(keys, dict) or not all(isinstance(e, dict) and isinstance(e.get("bug") or {}, dict) for e in keys.values()):
            raise ValueError("a torn table")
    except (o.Refused, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        raise Unread("S13's recurrence state does not read (%s)" % (e if isinstance(e, o.Refused) else type(e).__name__))
    return keys, late, began


def opened_since(o: Any, slug: str, logkey: str, sha: str) -> bool:
    """Whether an outage of key SHA moved on GitHub since the intake's cursor: S13 hears of it on the next intake only."""
    try:
        entry, table = intake_of(o, logkey), issue_classes.load_table()
        items = o.gh_lines("repos/%s/issues?state=all&sort=updated&direction=asc&per_page=100&since=%s" % (slug, quote(entry["since"])))
        return any(issue_classes.recur_eligible(i["title"], i.get("labels"), table)
                   and issue_classes.recur_key(i["title"], table)[2] == sha
                   for i in o.advance(items, entry["since"], entry.get("edge"))[0] if "pull_request" not in i)
    except (o.Refused, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        raise Unread("the logbook's newest issues do not read (%s)" % (e if isinstance(e, o.Refused) else type(e).__name__))


def key_of(b: SimpleNamespace, slug: str, keys: dict) -> Optional[str]:
    """The key of KEYS that is recurring bug B's: the one S13 bound to it, else the one its body names where S13 bound that
    to no bug. None for no such key, or for more than one."""
    bound = [sha for sha, e in keys.items() if (e.get("bug") or {}).get("number") == b.n
             and str(e["bug"].get("repo")).casefold() == slug.casefold()]
    if bound:
        return bound[0] if len(bound) == 1 else None
    return b.recur_key if b.recur_key in keys and not keys[b.recur_key].get("bug") else None


def openings(entry: dict) -> dict:
    """{what: [when, …]} that S13's ENTRY dates: its openings, its queued events and its bug's own opening."""
    try:
        out = {name: [stamp(x["ts"]) for x in entry.get(name) or []] for name in ("openings", "queue")}
        return dict(out, filed=[stamp(entry["bug"]["opened_at"])] if entry.get("bug") else [])
    except (ValueError, KeyError, TypeError) as e:
        raise Unread("S13's entry does not read (%s)" % type(e).__name__)


@contextmanager
def s13_still(o: Any) -> Iterator[bool]:
    """True while this holds S13's intake and recurrence locks, so no opening is kept or drained; False where one is busy."""
    held: list = []
    try:
        for take in (o.intake_lock, lambda: o.ops_s13.recur_lock(o)):
            lock = take()
            if lock is None:
                break
            held.append(lock)
        yield len(held) == 2
    finally:
        for lock in held:
            lock.close()
