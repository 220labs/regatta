"""The scope document's five-minute job: on its yard, else the configured primary laptop.

Only marker/count lines reach this job's log. Each child starts inside its own anchor, judges
authorization again and writes only console/. No pull, deploy or session is started. A model is, since
2026-12-29: at most every 30 minutes a scope, scope_brief writes the daily report's summary, by itself, on a
login that scope may use, its words and log kept in console/day/; HELM_DAY_JOB=0 turns it off.
"""
import argparse
import fcntl
import os
import subprocess
import sys
import time
from pathlib import Path

import helmlib
import scope_doc

HERE = Path(__file__).resolve().parent


def writer(c, sc):
    """Whether this host writes SC's document: its yard, else the primary laptop — lighthouse's health judges the
    writer by this same rule (scope_console.health). A `null` or empty yard is the core's "no yard" (scope_yard);
    a yard that is not a string is unread. This host as the core names it (host_name: `wharf-runs/host` first),
    PLAN_HOST for the suites."""
    yard = sc.get("yard")
    if yard is not None and not isinstance(yard, str):
        return False
    host = yard.strip() if isinstance(yard, str) and yard.strip() else c.primary_laptop()
    me = os.environ.get("PLAN_HOST") or c.host_name()
    return isinstance(host, str) and bool(host.strip()) and host.strip().lower() == me.strip().lower()


REFRESH_S = 280
REGISTRY_UNREAD = 4   # apart from 3, one scope unread here: install.sh installs past 3, never past this


def refresh(name, anchor):
    # The child's readers share a deadline 20 s before its kill, so a slow reader is unread, never the document.
    env = dict(os.environ, **{scope_doc.DEADLINE_ENV: str(time.time() + REFRESH_S - 20)})
    p = scope_doc.bounded([sys.executable, str(HERE / "scope_job.py"), "--scope", name], REFRESH_S, cwd=anchor, env=env)
    return p.returncode == 0


def run(dry=False, name=None):
    if dry and name:
        print("scope console: --dry-run cannot be combined with --scope", file=sys.stderr)
        return 2
    c = helmlib._common()
    reg, torn = c.read_registry()
    if torn or not isinstance(reg, dict):
        print("scope console: registry unread; no document written", file=sys.stderr)
        return REGISTRY_UNREAD
    scopes = c.confidential_scopes(reg=reg)
    if name:
        sc = scopes.get(name)
        if not isinstance(sc, dict) or not writer(c, sc):
            return 3
        return scope_doc.main(name)
    result = 0
    for n, sc in scopes.items():
        if not writer(c, sc):
            continue
        marker = c.scope_marker(n)
        key = (sc.get("repos") or [None])[0]
        if not isinstance(key, str) or c.is_glob(key):
            print("scope console %s: unread anchor" % marker)
            result = 3
            continue
        anchor = Path(key) if key.startswith("/") else c.PROJECTS / key
        try:
            scope_doc.judge(n, cwd=anchor)
            if dry:
                print("scope console %s: would refresh every 5 minutes" % marker)
                continue
            ok = refresh(n, anchor)
            # Fixed words only: a peer's stdout/stderr may name a repo, login or path.
            print("scope console %s: %s" % (marker, "refreshed" if ok else "unread"))
            result = max(result, 0 if ok else 3)
        except (scope_doc.Refused, OSError, ValueError, subprocess.TimeoutExpired):   # ValueError: a torn reply
            print("scope console %s: unread" % marker)
            result = 3
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--scope", help=argparse.SUPPRESS)  # authorized child inside its anchor
    args = ap.parse_args()
    if args.scope or args.dry_run:
        return run(args.dry_run, args.scope)
    c = helmlib._common()
    c.LOG_DIR.mkdir(parents=True, exist_ok=True)
    # Retain the inode: overlapping manual starts share the same lock as the timer.
    with (c.LOG_DIR / "scope-console.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        return run()


if __name__ == "__main__":
    sys.exit(main())
