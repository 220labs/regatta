#!/usr/bin/env python3
"""gate_errors — daily check for a model-gate site whose every call failed.
Reads this host's `gate.jsonl` (`$GATE_LOG`, else `common.LOG_DIR / "gate.jsonl"`), every row of the last 24 h by
`site`: a site with `MIN_ERRORS` or more `error` rows and no `ok` one is failing. A row the gate's own fence refused
(`refused:` in its error) is no failed call. Prints the site and the count alone, never an error, source or caller.
Its one argument, optional, is health's posted-state file: a site named there has recovered only once it answers.
Exits: 0 none failing, 2 log unreadable (keep posted state), 3 failing (`FAILING <site>: <count>` per site),
4 none failing, but a posted site has not answered (keep posted state)."""
import datetime as dt
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # cq: path-load resolves module find_core jev_drift
import find_core  # noqa: E402
import jev_drift  # noqa: E402  the same log, read by the same rules

WINDOW_S = 86400
MIN_ERRORS = 20
AHEAD_S = 300  # a row stamped further ahead than this was written under a wrong clock
SITE = re.compile(r"[A-Za-z0-9._-]{1,60}")


def label(site):
    """The name goes into a bulletin line sessions read: a site's shape, or no text of it."""
    return site if SITE.fullmatch(site) else "an unrecognised site"


def check(gate_log, now):
    """([(site, errors)] for every site that failed all its calls in the window, by name; the sites that answered)."""
    errors, answered = {}, set()
    for r in jev_drift._read_jsonl(gate_log):
        site, ts = r.get("site"), jev_drift._parse_ts(r.get("ts"))
        if not isinstance(site, str) or ts is None or not now - WINDOW_S <= ts <= now + AHEAD_S:
            continue
        if r.get("status") == "ok":
            answered.add(site)
        elif r.get("status") == "error" and "refused:" not in str(r.get("error")):
            errors[site] = errors.get(site, 0) + 1
    return ([(label(s), n) for s, n in sorted(errors.items()) if n >= MIN_ERRORS and s not in answered],
            {label(s) for s in answered})


def posted(state):
    """The sites health's posted line names (`<text>: <site>, <site>`), none when nothing is posted."""
    try:
        return set(Path(state).read_text(encoding="utf-8").strip().rpartition(": ")[2].split(", "))
    except FileNotFoundError:
        return set()


def main():
    hooks = str(find_core.hooks())
    if hooks not in sys.path:
        sys.path.insert(0, hooks)  # cq: path-load resolves module core
    import common
    now = float(os.environ.get("HEALTH_GATE_ERRORS_NOW") or dt.datetime.now(dt.timezone.utc).timestamp())
    try:
        failing, answered = check(os.environ.get("GATE_LOG") or str(common.LOG_DIR / "gate.jsonl"), now)
        silent = posted(sys.argv[1]) - answered if len(sys.argv) > 1 else set()
    except OSError as e:
        print("gate_errors: %s" % e, file=sys.stderr)
        return 2
    if failing:
        print("\n".join("FAILING %s: %d" % f for f in failing))
        return 3
    if silent:
        print("quiet: too few calls to judge, and none answered: %s" % ", ".join(sorted(silent)))
        return 4
    print("ok: no gate site failing every call")
    return 0


if __name__ == "__main__":
    sys.exit(main())
