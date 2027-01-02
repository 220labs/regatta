"""The Helm board's reading time: the page's part (board_seen.js) and the reader of what it sends.

    script()             the page's part, at the end of helm_render.board_page's BOARD_JS
    drain(mcp, space)    the room's `helm-seen` events as rows, read by the act drain once it has its answers

A row is {"start", "end"} in `<log dir>/owner-time/board-<yyyy-mm>.jsonl` (or $OWNER_TIME_DIR), read by plumb's owner_sources.py.
Only the owner's own are written, by the board's own judge of a viewer's name (board_input.default_owner_seen); while that cannot tell,
nothing is, and the same events are asked for again. Whoever opens the page sends what they like, so an event is bounded in
number, length and time. The act drain reads actions by their event name, so these events are nothing to it."""
import json
import os
import time
from pathlib import Path

import board_input

HERE = Path(__file__).resolve().parent
EVENT = "helm-seen"
EVERY = 3300        # the page sends once an hour
RETRY = 900         # a room that did not read costs its pass a request's timeout: not every pass
PAGES = 50
MOST = 200          # spells of one event: the page keeps no more (board_seen.js)
OLD = 14 * 86400    # a spell waits in the browser's store until the next visit, no longer than this


def script():
    """The page's part, or nothing: a board without its reading time is still the board."""
    try:
        return (HERE / "board_seen.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    except (OSError, UnicodeDecodeError):
        return ""


def _folder():
    import helmlib
    return Path(os.environ.get("OWNER_TIME_DIR") or helmlib._common().LOG_DIR / "owner-time")


def _rows(event, at):
    """The spells of an EVENT sent at AT as rows: a pair of times in order, no longer than a day, near the event's own time."""
    data = event.get("data")
    for pair in data["spells"][:MOST] if isinstance(data, dict) and isinstance(data.get("spells"), list) else ():
        # compared before anything is taken from it: a number may be past every float
        if isinstance(pair, list) and len(pair) == 2 and all(type(t) in (int, float) and at - OLD <= t <= at + 300 for t in pair) and 0 < pair[1] - pair[0] <= 86400:
            yield {"start": float(pair[0]), "end": float(pair[1])}


def _owners(event):
    """Whether the owner sent EVENT, or None where that cannot be told now."""
    frm = event.get("from")
    return board_input.default_owner_seen(frm.get("name") if isinstance(frm, dict) else None)


def _keep(state, said):
    tmp = state.with_name("%s.%d.tmp" % (state.name, os.getpid()))
    tmp.write_text(json.dumps(said), encoding="utf-8")
    tmp.replace(state)


def drain(mcp, space, now=None):
    """How many rows were written, at most once in EVERY seconds, RETRY after a read that failed; never raises: the drain it runs in has answers to take. An event
    is known by its own time: the room's positions start again when it is emptied. One read twice is a row twice, which one
    clock counts once."""
    now = time.time() if now is None else now
    try:
        folder = _folder()
        state = folder / "board-seen.json"
        try:
            was = json.loads(state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            was = {}
        if now - was.get("read", 0) < EVERY or now - was.get("tried", 0) < RETRY:
            return 0
        folder.mkdir(parents=True, exist_ok=True)
        _keep(state, dict(was, tried=now))   # before the read: a pass killed at its deadline tried too. `at` stays, so nothing is skipped
        after, upto, rows, unsure = 0, was.get("at", 0), [], False
        for _page in range(PAGES):
            got = mcp.call("live_events", {"uuid": space, "after": after, "wait_seconds": 0})
            events = [e for e in got["events"] if isinstance(e, dict)]
            for e in events:
                at = board_input._norm_at(e.get("at"))
                if e.get("name") == EVENT and was.get("at", 0) < at <= now + 300:
                    owners = _owners(e)
                    unsure = unsure or owners is None
                    rows += _rows(e, at) if owners else ()
                    upto = max(upto, at)
            top = max([after] + [e["seq"] for e in events if isinstance(e.get("seq"), int)])
            if top <= after:
                break
            after = top
        if unsure:
            rows, upto = [], was.get("at", 0)
        with open(folder / time.strftime("board-%Y-%m.jsonl", time.localtime(now)), "a", encoding="utf-8") as out:
            out.writelines(json.dumps(r) + "\n" for r in rows)
        _keep(state, {"read": now, "at": upto})
        return len(rows)
    except Exception:   # noqa: BLE001  # cq: broad-except the board's answers never wait on its reading time: a later pass asks again
        return 0
