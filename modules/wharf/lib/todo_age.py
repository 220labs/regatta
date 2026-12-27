"""todo-md stale, and the note `lint --base` prints: how far TODO.md is over its cap, and which items are old.

The list says of itself that 10 items is its cap, and nothing counted them: it held 223 on 2026-12-26, 107 of them
first dated more than 30 days before (Evolve 2026-12-26, F5). Both reads here only say so. Neither fails anything, edits
the list or uses the network: what happens to an old item is a person's decision.

An item's age is its first valid `yyyy-mm-dd`, wherever in the item it stands: a date in a cited doc's name counts, so an
item that opens on an older doc reads as old as that doc.

Standard library only, the core not needed. Every function takes `tm`, the todo-md module, whose parser this is.
"""
from __future__ import annotations

import datetime as dt
import os
import re
from typing import Any, Optional

CAP = 10       # the list's own header and wharf's /todo skill say it: "5 is comfortable, 10 is the cap"
DAYS = 30
DATE_RE = re.compile(r"(?<!\d)([0-9]{4}-[0-9]{2}-[0-9]{2})(?!\d)")


def first_date(text: str) -> Optional[dt.date]:
    """The first `yyyy-mm-dd` in TEXT that is a day of the calendar, or None."""
    for m in DATE_RE.finditer(text):
        try:
            return dt.date.fromisoformat(m.group(1))
        except ValueError:
            continue
    return None


def stale(tm: Any, repo: str, days: int = DAYS) -> int:
    """Print the count against the cap, each item first dated more than DAYS days ago (oldest first, the list's order
    within a day), and how many items carry no date."""
    tp = tm.todo_path(repo)
    if not os.path.isfile(tp):
        tm.die(f"no TODO.md in {repo}", 1)
    lines, items = tm.parse(tm.read_todo(tp))
    today, old, undated = dt.date.today(), [], 0
    for start, end, iid, num, _w in items:
        day = first_date("\n".join(lines[start:end]))
        if day is None:
            undated += 1
        elif (today - day).days > days:
            old.append((day, iid or ("#" + num if num else "?"), tm.title_of(lines[start])))
    print(f"{len(items)} items, cap {CAP}")
    for day, name, title in sorted(old, key=lambda row: row[0]):
        print(f"{name}\t{day}\t{title}")
    print(f"{undated} items with no date")
    return 0


def command(tm: Any, rest: list) -> int:
    """stale's arguments."""
    days, pos, it = DAYS, [], iter(rest)
    for a in it:
        if a == "--days":
            n = next(it, "")
            if not re.fullmatch(r"[0-9]{1,6}", n):
                tm.die("--days needs a number of days")
            days = int(n)
        elif a.startswith("-"):
            tm.die(f"unknown flag {a}")
        else:
            pos.append(a)
    if len(pos) > 1:
        tm.die("stale takes one repo")
    return stale(tm, tm.top(pos[0] if pos else "."), days)


def growth(tm: Any, repo: str, ref: str, now: int) -> str:
    """The lint's note when the list's NOW items are over the cap and more than at the merge base with REF; "" when
    they are not, or when git cannot say what the merge base held."""
    if now <= CAP:
        return ""
    then = tm.base_list(repo, ref)
    if then is None:
        return ""
    was = len(tm.parse(then)[1])
    if now <= was:
        return ""
    return (f"TODO.md: {now} items, {was} at the merge base with {ref}: this branch grows a list over its cap of {CAP} "
            "(`todo-md stale` lists the old ones)")
