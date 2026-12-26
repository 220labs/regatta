#!/usr/bin/env python3
"""stalls_archive — daily copy of the fleet queue's `depart` and `put` moves for plumb's stalls bench.
Reads the whole `dispatch-queue moves --json` log (or `$HEALTH_STALLS_QUEUE_CMD`'s) and appends new `depart`
and `put` rows by `uid` to `$STALLS_ARCHIVE` (else `common.LOG_DIR / "bench/stalls/moves.jsonl"`), with no
import of plumb. Exits 0 on success or missing peer; 2 on failure: a failed read adds nothing, and a write cut
short keeps the rows that landed, the next run adding the rest."""
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # cq: path-load resolves module find_core
import find_core  # noqa: E402

KEPT_MOVES = frozenset(("depart", "put"))
MOVES_TIMEOUT = 180   # past the verb's own bounds: its wait for the clone's lock, its fetch, its read
CACHED_CODE = 5       # == dispatch-queue's MOVES_CACHED: `moves --cached-code` read this host's last fetch


def _parse_jsonl(text):
    rows = []
    for line in (text or "").splitlines():
        if line.strip():
            try:
                d = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(d, dict):
                rows.append(d)
    return rows


def _read_archive(path):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        if os.path.lexists(path):
            raise
        return [], ""
    return _parse_jsonl(text), text


def _row_key(r):
    uid = r.get("uid")
    return ("uid", uid) if isinstance(uid, str) and uid else (
        "fallback", json.dumps([r.get("move"), r.get("key"), r.get("at"), r.get("id")], sort_keys=True))


def _row_ats(rows):
    return [r["at"] for r in rows if isinstance(r.get("at"), int) and not isinstance(r["at"], bool) and r["at"] > 0]


def load_moves(cmd, timeout=MOVES_TIMEOUT):
    """(rows, stale, error). The whole log every day: a host's line can reach it days after its `at`, so a watermark
    would skip it. Stale: the queue's home did not answer, and the rows are this host's last fetch."""
    try:
        r = subprocess.run(list(cmd) + ["moves", "--json", "--cached-code", "--since", "0"], capture_output=True,
                           encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, False, "dispatch-queue moves timed out after %ds" % timeout
    except OSError as e:
        return None, False, "dispatch-queue moves could not run (%s)" % (e.strerror or e)
    if r.returncode not in (0, CACHED_CODE):
        err = next((ln.strip() for ln in reversed((r.stderr or "").splitlines()) if ln.strip()), "")
        return None, False, "dispatch-queue moves exited %d%s" % (r.returncode, " (%s)" % err[:160] if err else "")
    rows = _parse_jsonl(r.stdout)
    if (r.stdout or "").strip() and not rows:
        return None, False, "dispatch-queue moves printed no JSON record"
    return rows, r.returncode == CACHED_CODE, None


def archive(live, path):
    """(added, kept): LIVE's new depart and put rows appended, the archive read and written under one lock, so two
    passes at once add a row once."""
    path, kept = Path(path), [r for r in live if r.get("move") in KEPT_MOVES]
    if not kept:
        return 0, len(_read_archive(path)[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(path.name + ".lock"), "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows, raw = _read_archive(path)
        seen, new = {_row_key(r) for r in rows}, []
        for r in kept:
            k = _row_key(r)
            if k not in seen:
                seen.add(k)
                new.append(r)
        if new:
            with open(path, "a", encoding="utf-8") as fh:
                if raw and not raw.endswith("\n"):
                    fh.write("\n")
                fh.writelines(json.dumps(r, sort_keys=True) + "\n" for r in new)
    return len(new), len(rows) + len(new)


def _oldest_day(rows):
    ats = _row_ats(rows)
    try:
        return dt.datetime.fromtimestamp(min(ats), dt.timezone.utc).strftime("%Y-%m-%d") if ats else ""
    except (OverflowError, OSError, ValueError):
        return ""


def main():
    hooks = str(find_core.hooks())
    if hooks not in sys.path:
        sys.path.insert(0, hooks)  # cq: path-load resolves module core
    import common
    override = os.environ.get("HEALTH_STALLS_QUEUE_CMD")
    dq = None if override else common.tool("dispatch-queue")
    if not override and not dq:
        print("wharf-runs' dispatch-queue not installed — skipped")
        return 0
    cmd = [override] if override else [sys.executable, str(dq)]
    arch = Path(os.environ.get("STALLS_ARCHIVE") or (Path(common.LOG_DIR) / "bench" / "stalls" / "moves.jsonl"))
    try:
        _read_archive(arch)   # before the fetch: an archive that does not read takes no row
    except OSError as e:
        print("archive %s unreadable (%s) — nothing added" % (arch, e.strerror or e), file=sys.stderr)
        return 2
    live, stale, err = load_moves(cmd)
    if err:
        print("%s — nothing added" % err, file=sys.stderr)
        return 2
    try:
        added, total = archive(live, arch)
    except OSError as e:
        print("archive %s not fully written (%s); the next run adds the rest" % (arch, e.strerror or e), file=sys.stderr)
        return 2
    oldest = _oldest_day(live)
    print("+%d row(s), %d kept in %s%s%s" % (added, total, arch, ", oldest %s" % oldest if oldest else "",
                                             " (this host's last fetch: the home did not answer)" if stale else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
