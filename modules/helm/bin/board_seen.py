"""The Helm board's reading time: the page's part (board_seen.js) and the reader of what it sends.

    script()             the page's part, for helm_render.board_page:   fill["BOARD_JS"] += "\\n" + board_seen.script()
    drain(mcp, space)    the room's `helm-seen` events as rows, for the act drain, after its _room_actions(…)

A row is {"start", "end", "who"} in `<log dir>/owner-time/board-<yyyy-mm>.jsonl` (or $OWNER_TIME_DIR), read by plumb's
owner_sources.py, which keeps the owner's own by `who`, the display name the room gives a viewer. Not connected yet: the two lines
above go into helm_render.py. The act drain reads actions by their event name, so these events are nothing to it."""
import json
import os
import time
from pathlib import Path

import board_input

HERE = Path(__file__).resolve().parent
EVENT = "helm-seen"
EVERY = 3300        # the page sends once an hour
PAGES = 50


def script():
    """The page's part, or nothing: a board without its reading time is still the board."""
    try:
        return (HERE / "board_seen.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    except (OSError, UnicodeDecodeError):
        return ""


def _folder():
    import helmlib
    return Path(os.environ.get("OWNER_TIME_DIR") or helmlib._common().LOG_DIR / "owner-time")


def _rows(event, now):
    """EVENT's spells as rows: a pair of times in order, no longer than a day and not in the future."""
    data, frm = event.get("data"), event.get("from")
    who = str(frm.get("name") or "") if isinstance(frm, dict) else ""
    for pair in data.get("spells") or () if isinstance(data, dict) and isinstance(data.get("spells"), list) else ():
        if isinstance(pair, list) and len(pair) == 2 and all(type(t) in (int, float) for t in pair) and 0 < pair[1] - pair[0] <= 86400 and pair[1] <= now + 300:
            yield {"start": pair[0], "end": pair[1], "who": who}


def drain(mcp, space, now=None):
    """How many rows were written, at most once in EVERY seconds; never raises: the drain it runs in has answers to take. An event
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
        if now - was.get("read", 0) < EVERY:
            return 0
        after, upto, rows = 0, was.get("at", 0), []
        for _page in range(PAGES):
            got = mcp.call("live_events", {"uuid": space, "after": after, "wait_seconds": 0})
            events = [e for e in got["events"] if isinstance(e, dict)]
            for e in events:
                at = board_input._norm_at(e.get("at"))
                if e.get("name") == EVENT and at > was.get("at", 0):
                    rows += _rows(e, now)
                    upto = max(upto, at)
            top = max([after] + [e["seq"] for e in events if isinstance(e.get("seq"), int)])
            if top <= after:
                break
            after = top
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / time.strftime("board-%Y-%m.jsonl", time.localtime(now)), "a", encoding="utf-8") as out:
            out.writelines(json.dumps(r) + "\n" for r in rows)
        tmp = state.with_name("%s.%d.tmp" % (state.name, os.getpid()))
        tmp.write_text(json.dumps({"read": now, "at": upto}), encoding="utf-8")
        tmp.replace(state)
        return len(rows)
    except Exception:   # noqa: BLE001  # cq: broad-except the board's answers never wait on its reading time: the next hour asks again
        return 0
