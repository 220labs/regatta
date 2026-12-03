"""The board's reading of plumb's day-report (the issue loop's S16, docs/issue-loop-2026-11-21.md).

Reads, writes nothing and asks no host: the report.json of each of the last days under day-report's own folder on
this Mac (usage-report's local reports, day/), and the page's stable link (space.json there). Only usage-report's
rendering Mac writes that folder, so a board rendered on another Mac says unread.

A stored day is shown only while it may still be: day-report's own page lists it (site/reports.js, rebuilt at each
write, so a day it took off after a later exclusion stays off here), and the confidential fence and the guarded list
read today as they did when it was written (its `fence` and `guard` digests, judged by day-report's own functions).
Anything else is a day that says why it is unread, never an empty one (R15). What of a shown day reaches the page
is the caller's field allowlist (helm_render's DAY_ALLOW). Stdlib only, Python 3.9.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from typing import Any, Callable

DAYS = 7   # the day switch's span, the board's other Reports view's
DAY_DIR_RE = re.compile(r"^\d{4}-\d\d-\d\d$")
LINK_RE = re.compile(r"^https://[^\s<>\"'`]+$")
HELD = "held back: written under another fence or guarded list, or day-report's own page has dropped it since"


def _nothing(state: str, why: str, url: str | None = None) -> dict:
    return {"state": state, "why": why, "url": url, "days": []}


def _load(path: Path) -> Any:
    ld = SourceFileLoader("day_report_board", str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(mod)   # cq: path-load day-report is plumb's peer script, no package
    return mod


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _link(base: Path) -> str | None:
    rec = _json(base / "space.json")
    url = rec.get("url") if isinstance(rec, dict) else None
    return url if isinstance(url, str) and LINK_RE.match(url) else None


def _listed(base: Path) -> set | None:
    """The days day-report's page holds (site/reports.js: `window.REPORTS = {…};`), None when it does not read."""
    try:
        text = (base / "site" / "reports.js").read_text(encoding="utf-8")
        days = json.loads(text.split("=", 1)[1].strip().rstrip(";"))
    except (OSError, ValueError, IndexError):
        return None
    return set(days) if isinstance(days, dict) else None


def _is_day(name: str) -> bool:
    """A folder name that is a real calendar day: a hand-made 2026-11-31 is skipped, never the whole view's ValueError."""
    if not DAY_DIR_RE.match(name):
        return False
    try:
        dt.date.fromisoformat(name)
    except ValueError:
        return False
    return True


def _span(dr: Any, base: Path) -> list:
    """The days the switch offers, oldest first: up to DAYS calendar days ending at the newest one that is due by
    day-report's own rule (or written already), from the oldest written one, so a day it never wrote shows as unread
    and a fresh install shows no empty week."""
    now = dr.now()
    today = now.date().isoformat()
    # a day after today (a mistyped `day-report --day`, a hand-made folder) never moves the switch's end
    written = sorted(p.name for p in base.iterdir() if _is_day(p.name) and p.name <= today and p.is_dir())
    if not written:
        return []
    due = now.date() - dt.timedelta(days=1)
    while now.timestamp() - dr.window(due.isoformat())[1].timestamp() < dr.SETTLE:
        due -= dt.timedelta(days=1)
    last = max(due, dt.date.fromisoformat(written[-1]))
    first = max(dt.date.fromisoformat(written[0]), last - dt.timedelta(days=DAYS - 1))
    return [(first + dt.timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]


def _day(base: Path, day: str, listed: set, marks: tuple, keep: Callable) -> dict:
    f = base / day / "report.json"
    if not f.is_file():
        return {"day": day, "unread": "no report was written for this day on this Mac"}
    rep = _json(f)
    if not isinstance(rep, dict) or rep.get("day") != day:
        return {"day": day, "unread": "its report.json did not read"}
    if day not in listed or (rep.get("fence"), rep.get("guard")) != marks:
        return {"day": day, "unread": HELD}
    return keep(rep)


def _reports(dr: Any, base: Path, keep: Callable) -> dict:
    """Every answer carries day-report's zone once it has loaded, so an unread day's label names the zone its days are
    cut in, never the board's guess."""
    return dict(_answer(dr, base, keep), tz=dr.TZ_LABEL)


def _answer(dr: Any, base: Path, keep: Callable) -> dict:
    url = _link(base)
    if not base.is_dir():
        return _nothing("unread", "no report is written on this Mac (usage-report's rendering Mac writes it)", url)
    parsed = dr.common.read_registry()
    with dr.ur.peers_snapshot(parsed):   # one read of the node folders for the refusal and the print
        refused = dr.ur.push_refused(parsed)
        fence = None if refused else dr.ur.fence_print(parsed)
    _, guard_unread, guard = dr.guard()
    if fence is None or guard_unread or guard is None:
        # one wording for every road: usage-report's own reason can name a node folder, so it is never passed on
        return _nothing("unread", "the confidential fence or the guarded repos' list cannot be judged here, so no day is shown", url)
    listed = _listed(base)
    if listed is None:
        return _nothing("unread", "day-report's page data (site/reports.js) did not read", url)
    days = [_day(base, d, listed, (fence, guard), keep) for d in _span(dr, base)]
    if not days:
        return _nothing("unread", "no day has been written here yet", url)
    return {"state": "ok", "why": "", "url": url, "days": days}


def _folder(dr: Any) -> Path:
    """day-report's folder: usage-report's `local_reports`, read from its settings file alone. Its load_config()
    also asks every login's config dir (a subprocess), which a board pass has no use for."""
    raw = _json(dr.ur.CONFIG) if dr.ur.CONFIG.is_file() else {}
    if not isinstance(raw, dict):
        raise ValueError("usage-report's settings did not read")
    local = dr.ur.opt_path("USAGE_LOCAL_REPORTS", raw, "local_reports", str(dr.common.LOG_DIR / "reports"))
    return Path(local or dr.common.LOG_DIR / "reports") / "day"


def read(tool: Path | None, keep: Callable, blind: bool) -> dict:
    """The board's `day_report`: {"state": "ok" | "off" | "unread", "why", "url", "days"}. TOOL is day-report's path
    (None: not installed, "off"), KEEP the field allowlist over one day's report, BLIND the board's own word that its
    guards cannot be trusted. Never raises: a failure is "unread", named by its type alone (a message could name a
    scope)."""
    if not tool:
        return _nothing("off", "no day-report on this install")
    if blind:
        return _nothing("unread", "the guarded repos' list or the scope registry did not read")
    # day-report and usage-report turn bytecode off and grow sys.path as they load: the board process keeps its own
    flag, path = sys.dont_write_bytecode, list(sys.path)
    sys.dont_write_bytecode = True
    try:
        dr = _load(Path(tool))
        return _reports(dr, _folder(dr), keep)
    except (Exception, SystemExit) as e:   # cq: broad-except an unread report never costs the board
        print("helm board: the day report did not read (%s)" % type(e).__name__, file=sys.stderr)
        return _nothing("unread", "day-report's figures did not read here (%s)" % type(e).__name__)
    finally:
        sys.dont_write_bytecode, sys.path[:] = flag, path
