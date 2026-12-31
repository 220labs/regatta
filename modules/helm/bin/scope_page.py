"""`helm report --scope NAME [--day YYYY-MM-DD] [--open]`: a confidential scope's daily report as one page of its own.

Written from inside the scope and refused elsewhere, as `helm board --scope` is (scope_doc.judge). It is the board's own
Reports view with that scope's days inlined, so it needs no server and reads nothing when it opens; it is kept as
`console/report.html` in the anchor's git common dir, mode 0600, and never deployed. The summary is written first where
one is due and a login has room; else the page holds the last one, or the counted one. Stdlib only, Python 3.9.
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import day_brief
import helmlib
import scope_brief
import scope_days
import scope_doc

PAGE = "report.html"
BRIEF_S = day_brief.CALL_S + 60   # the one day's call, its login pick and its pull requests' words
# What the board draws around the Reports view acts on the shared board: not on a page kept to be read.
READ_ONLY = """<style>
.strip, .tabbar, .side, .savebar, .idea-fab, .pane, .csheet, .horizon { display: none !important; }
.frame { display: block !important; max-width: 1012px; margin: 0 auto !important; }
</style>
<script>
window.__q = "?view=reports&day=%s";
</script>
"""


def tasks_of(at):
    """Every ship's tasks as overview_state hands them to a scope's document, without the board's whole pass."""
    import helm_render as hr
    out = []
    for pid in helmlib.list_plans():
        try:
            out += hr._report_tasks(helmlib.state(pid, at))
        except Exception:   # noqa: BLE001  # cq: broad-except a torn ship costs itself, as on the board
            continue
    return out


def _write_brief(name, day):
    """scope_days.report's ASK: the shown day's summary, in a child of its own with an end."""
    def ask(_folder, _days, _key):
        if os.environ.get("HELM_DAY_JOB") == "0" or os.environ.get("PLAN_NO_GH"):
            return
        env = dict(os.environ, PLAN_CACHE_DIR=shared) if shared else {k: v for k, v in os.environ.items() if k != "PLAN_CACHE_DIR"}
        try:
            scope_doc.bounded(scope_brief.command(name, day), BRIEF_S, env=env)
        except (OSError, subprocess.TimeoutExpired):
            pass   # cq: silent-handler the last summary, or the counted one, stands
    shared = os.environ.get("PLAN_CACHE_DIR")   # before private() moves it
    return ask


def write(name, day=None, cwd=None):
    """(the page's path, the sources that did not read), or Refused; ValueError for a day outside the week."""
    import helm_render as hr
    import scope_reports
    c, reg, sc, console = scope_doc.judge(name, cwd)
    scope_doc.no_link(console)
    now = time.time()
    dates = [d["date"] for d in hr.reports_view([], now, empty=True)]
    day = day or dates[-1]
    if day not in dates:
        raise ValueError("the report holds %s to %s" % (dates[0], dates[-1]))
    ratio = c.cost_ratio()[0]
    ratio = ratio if scope_reports.number(ratio) else None
    state = {"kind": "scope", "scope": name, "as_of": now, "host": helmlib.host(), "tz": hr.board_tz(), "columns": [], "queue": {}, "later": [],
             "header": {"needs_owner": 0, "owner": helmlib.columns()[0], "host": helmlib.host(), "ratio": ratio, "marker": c.scope_marker(name)}}
    with ThreadPoolExecutor(max_workers=len(scope_reports.DAY_READERS)) as ex:
        early = scope_reports.start(ex, name, scope_reports.DAY_READERS)
        scope_reports.attach(state, name, c, reg, sc, tasks_of(now), ratio, early=early, console=console, ask=_write_brief(name, day))
    page = hr.board_page(state, "%s: daily report" % name, receipts={}, figures=scope_days.pictures(console, state["days"]))
    head, body = page.split("</head>", 1)
    page = head + READ_ONLY % day + "</head>" + body
    c2, reg2, _, there = scope_doc.judge(name, cwd)   # the readers take minutes: the fence that stands now decides
    if there != console or scope_days.fence_key(reg2, c2.confidential_scopes(reg=reg2)) != scope_days.fence_key(reg, c.confidential_scopes(reg=reg)):
        raise scope_doc.Refused("the registry changed while the report was read: run it again")
    scope_doc.no_link(console)
    scope_doc._write(console / PAGE, page)
    unread = sorted(k for k, v in state["reports"]["sources"].items() if v["state"] != "ok" and k != "weekly")
    return console / PAGE, unread


def main(name, day=None, show=False, cwd=None):
    try:
        path, unread = write(name, day, cwd)
    except scope_doc.Refused as e:
        print("helm report --scope: refused — %s" % e, file=sys.stderr)
        return scope_doc.REFUSED
    except ValueError as e:
        print("helm report --scope: %s" % e, file=sys.stderr)
        return 2
    except (OSError, subprocess.SubprocessError) as e:   # never its own words: they name the scope's paths
        print("helm report --scope: the page was not written: a file or a command of the scope did not answer (%s)" % type(e).__name__, file=sys.stderr)
        return 1
    print(path)
    if unread:
        print("not read this time: %s" % ", ".join(unread), file=sys.stderr)
    if show:
        import helm_render as hr
        if hr._unattended():
            print("helm report --scope: not opened, nobody is at this machine", file=sys.stderr)
        else:
            import webbrowser
            webbrowser.open(path.as_uri())
    return 0
