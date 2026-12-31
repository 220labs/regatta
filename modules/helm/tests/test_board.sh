#!/usr/bin/env bash
# Tests for the helm board's shell (helm-board-ux S3, docs/helm-board-ux-2026-10-26.md): board_page() fills board.html
# with board.css, board_voice.js, board_idea.js, board.js, keel's foundation and the first snapshot in one pass; without keel or a shell file it is the
# plain page; overview() writes the shell; the header carries the week's ratio. Then, under headless Chrome, the shell at
# 1440, 921 (the tab bar's row, in spacesheep's reserves), 720 and a true 390 (an iframe of that width: headless Chrome lays a narrower window out at 500), both themes,
# read by tests/board_selftest.js, and the poll's reconcile case: a typed answer and the find field survive three polls,
# a reorder and their card leaving. S12 reads Fleet (the lanes, their stripes, each cell), Ships (the ladder, or a card
# per ship at 390) and a ship's page (its facts, the mode switch and yolo's confirm, the fireworks) in every shell frame.
# Without Chrome the render cases say they are skipped; off a Mac too, unless HELM_BOARD_ANY_OS=1. No network, no model.
#   bash modules/helm/tests/test_board.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
TD="$(cd "$(dirname "$0")" && pwd)"
export REGATTA_HOME="$(cd "$B/../../.." && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/helm-board.XXXXXX"); trap 'rm -rf "$T"' EXIT
. "$TD/config_fixture.sh"; fixture_config "$T/config"
export PLANS_DIR="$T/plans" PLAN_HOST=testhost PLAN_PROJECTS_DIR="$T/projects" PLAN_CACHE_DIR="$T/cache" HOME="$T/home" \
  PLAN_NO_GH=1 PLAN_NO_DEPLOY=1 SURFACES_FILE="$T/surfaces.json" ASK_SESSIONS_DIR="$T/sess" ASK_CACHE_DIR="$T/askcache" \
  COST_RATIO="$T/ratio.json" PLAN_NO_MEMO=1 PLAN_PROJECTS_ROOT="$T/projects-root" USAGE_DATA="$T/usage" \
  STALLS_PEERS= STALLS_REPOS= STALLS_ORCA=0 STALLS_CANARY=0 PLAN_NO_WHARF=1 PLAN_NO_HOSTS=1 MEMO_SHEEP_BIN=   # test_helm.sh's guards (PLAN_NO_HOSTS: no `hosts --json`, test_engine.sh's): no ssh, no Orca app, no real repo
unset CLAUDE_CONFIG_DIR   # the week line from the moved HOME, never this login's
# the moved HOME drops check.yml's git identity, and the S4 case commits through keel's plumb_commit (AGENTS.md's trap)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
printf %s "{\"providers\": {\"anthropic\": {\"ratio\": 0.0166, \"week_ending\": \"2026-11-01\"}}}" > "$T/ratio.json"
unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ATTENDED WEEKLY_RUN HELM_BOARD_POLL STALLS_DEADLINE
mkdir -p "$HOME" "$PLANS_DIR" "$PLAN_PROJECTS_DIR"
fails=0

python3 "$TD/records.py" "$B" "$T"; rc=$?
check "$rc" 0 "board discovery reads workflow records through the real keel"
if [ "${1:-}" = --records ]; then exit "$rc"; fi

python3 "$TD/test_landed_answers.py"; rc=$?
check "$rc" 0 "landed board/page answers stay off the spent branch"

# the fixture: an owner's column of asks in six docs (S11: each with keel's tier, its options, its section; two docs of
# one question, batched), an Embark memo, a ready PR; the other columns with costs; fifteen ships at sea and two home.
# `g8` builds a night of the doc's G8 size: 106 owner cards, 55 decisions in 33 docs and 51 others.
cat > "$T/fixture.py" <<'PY'
import json, sys, time
sys.path.insert(0, sys.argv[1])
import helm_render as h
OPTS = [["A", "the fast road, one host"], ["B", "the safe road, a second host"], ["C", "wait a week and read the runs again"]]
def ask(own, key, item, title, tier, cls, rec, now, d, waits=()):
    return {"column": own, "kind": "ask", "key": key + "#" + item, "item": item, "title": title, "repo": "demo",
            "ref": key.split(":")[-1] + "#" + item, "reversible": "no" if tier in ("irreversible", "held") else "yes", "recommended": rec or "A if the probe passes",
            # a conditional's row is the poll's own shape, its third field said: apart, the board reads it as unmarked
            "tier": [tier, cls, "reversible"] if cls == "conditional" else tier, "cls": cls, "rec": rec, "options": OPTS, "step_waits": list(waits), "updated": now - 3600 * (d + 1),
            "section": {"crumb": "The road", "above": "The hard trade-off: speed against a **second host**.", "item": "- **%s — %s**" % (item, title),
                        "table": {"head": ["Option", "Cost"], "rows": [["A", "one host"], ["B", "two hosts"]]}},
            "github": "https://example.invalid/d%d" % d, "course": "https://example.invalid/course/d%d" % d}
def state(g8=False):
    cols = h.board_columns(); own = cols[0]; now = time.time()
    cards, docs = [], []
    # (title, ship, mode, rank, [(tier, cls, rec)]): doc 0 a step waits on; doc 1 holds money; doc 2 all safe (auto folds
    # them); doc 3 one safe question (batched, folded); doc 4 one irreversible (batched, no run: ask); doc 5 Take's: two
    # safe, one irreversible
    plan = [("Tide tables for the fleet queue", "fleet-queue", "ask", 0, [("safe", "", "A"), ("irreversible", "", "B"), ("yours", "conditional", "")]),
            ("Harbour lights </script><b>x</b> and <!--<script> too", None, "ask", 1, [("held", "money", "A"), ("safe", "", "B")]),
            ("{{STATE}} in a title", None, "auto", 2, [("safe", "", "A"), ("safe", "", "C")]),
            ("One small question", None, "auto", 2, [("safe", "", "B")]),
            ("Another small one", None, None, 2, [("irreversible", "", "A")]),
            ("Take the safe ones", None, "ask", 2, [("safe", "", "A"), ("safe", "", "B"), ("irreversible", "", "C")])]
    if g8:   # 33 docs, 55 decisions: 22 of two questions, 11 of one, the modes and tiers of a night
        tiers = [("safe", "", "A"), ("irreversible", "", "B"), ("held", "money", "A"), ("yours", "conditional", ""), ("safe", "", "B")]
        plan = [("A doc of the night %d" % i, None, (None, "ask", "dnd")[i % 3], 0 if i < 3 else 2, [tiers[(i + j) % 5] for j in range(2 if i < 22 else 1)]) for i in range(33)]
    for d, (title, ship, mode, rank, qs) in enumerate(plan):
        key = "demo@claude/laptop/2026-11-01-d%d:docs/d%d.md" % (d, d)
        items = []
        for i, (tier, cls, rec) in enumerate(qs, 1):
            c = ask(own, key, "D%d" % i, "D%d of %s" % (i, title), tier, cls, rec, now, d, ("S4",) if d == 0 and i == 1 else ())
            if ship:
                c["plan"] = ship
            if d == 0:   # S12: doc 0's asks sail with ship 0, as plan_cards() names a card's ship
                c["plan_id"] = "ship0"
            cards.append(c); items.append(c["key"])
        g = {"key": key, "title": title, "repo": "demo", "items": items, "open": len(items), "rank": rank, "why": "↑ first: S4 waits on D1" if rank == 0 else "oldest first",
             "oldest": h.helmlib.iso(now - 86400), "summary": "The board reads one doc at a time. Then more.", "github": "https://example.invalid/d%d" % d,
             "course": "https://example.invalid/course/d%d" % d}
        if ship: g.update(ship=ship, ship_id=ship)
        if mode: g["mode"] = mode
        docs.append(g)
    land = []
    for i in range(1 if not g8 else 13):
        c = {"column": own, "kind": "pr", "key": "pr-%d" % (i + 1), "title": "A ready pull request %d" % (i + 1), "repo": "demo", "url": "https://example.invalid/pr/%d" % (i + 1)}
        if i == 0:   # pr-1 holds a 60-character unbroken path in its title and ref: the shell's read that it wraps inside its card
            c.update(title="A ready pull request on `state/regatta/tidy/the_long_repository_name_held_in_one.json`",
                     ref="state/regatta/tidy/the_long_repository_name_held_in_one.json")
        cards.append(c)
        land.append("pr-%d" % (i + 1))
    cards.append({"column": own, "kind": "memo", "label": "Embark", "key": "memo-1", "title": "Embark: the week's memo", "repo": "demo", "open": 2, "course": "https://example.invalid/memo", "hash": "m1"})
    groups = [["memo", ["memo-1"]], ["land", land]]
    if g8:   # the rest of the 51: stalls, sessions waiting, people
        un, pe = [], []
        for i in range(24):
            k = "st-%d" % i; un.append(k)
            cards.append({"column": own, "kind": ("stall", "waiting", "lookout")[i % 3], "key": k, "title": "A run that stopped %d" % i, "repo": "demo"})
        for i in range(13):
            k = "pe-%d" % i; pe.append(k)
            cards.append({"column": own, "kind": "human", "key": k, "title": "A person's line %d" % i, "repo": "demo"})
        groups += [["unstick", un], ["people", pe]]
    # S12: each card names its ship (plan_id, task) as plan_cards() does; the tiny run and the PR sail loose
    others = [{"column": "Running", "kind": "task", "title": "S3 the shell", "plan": "board", "plan_id": "ship0", "task": "s0", "by": "worker", "cost": 0.7, "est": 0.2},
              {"column": "Blocked", "kind": "task", "title": "S5 waits on D3", "plan": "board", "plan_id": "ship1", "task": "s3", "cost": 0.05, "blockers": ["D3"]},
              {"column": "Done today", "kind": "done", "title": "S2 landed", "plan": "board", "plan_id": "ship15", "cost": 1.2, "updated": now - 600},
              {"column": "Done today", "kind": "done", "title": "a tiny run", "plan": "board", "cost": 0.00005},
              {"column": "Parked / Relayed", "kind": "task", "title": "S6 parked", "plan": "board", "plan_id": "ship0", "task": "s2", "parked": ["S4", "S5"], "open": 3},
              # round 2: a relayed irreversible ask yolo would take, a stall that keeps its evidence, another person's card
              {"column": "Parked / Relayed", "kind": "ask", "title": "RELAYED one-way ask", "key": "relay-1", "plan_id": "ship0", "reversible": "no", "recommended": "B"},
              {"column": "Blocked", "kind": "stall", "title": "STALLCARD", "plan_id": "ship2", "evidence": "EVIDENCELINE", "rule": "S1 gone 3h", "action": "retry", "updated": now - 600},
              {"column": cols[1], "kind": "human", "title": "PERSONCARD", "plan_id": "ship2", "updated": now - 60}]
    columns = [{"name": n, "cards": [c for c in cards + others if c["column"] == n]} for n in cols]
    ships = []
    for i in range(17):
        done = 4 if i >= 15 else i % 4
        bars = [{"id": "s%d" % j, "title": "step %d" % j, "status": "done" if j < done else "running" if j == done else "planned",
                 "start": now - 7200, "end": now + 3600 * j - (3 - j) * 7200 * (j < done), "cost": 0.3, "deps": ["s%d" % (j - 1)] if j else [],
                 "started": now - 7200 * (4 - j) if j <= done else None, "by": "worker",
                 "progress": "writing the ladder" if j == done else None} for j in range(4)]
        # S2's ladder: a due date (six already past), a projected ETA with its slip, two ships home, one with unestimated steps
        due, start = now + (i - 6) * 43200, now - 3 * 86400 + i * 3600
        home = now - 3600 * (i - 14) if done == 4 else None
        eta = None if home else now + 3 * 3600 * (i + 1)
        land = home or eta
        ladder = {"start": start, "due": due, "eta": eta, "shipped": home, "slip_days": round((land - due) / 86400.0, 1), "late": land > due,
                  "step_len": 3600, "hill": {"decisions": None, "steps": [done, 4]}, "spent": 1.0, "est_to_go": 0.5, "est": 1.5,
                  "to_go_from": {"none": 1} if i == 3 else {"skipper": 4 - done}}
        ships.append({"id": "ship%d" % i, "plan": "ship %d" % i, "bars": bars, "totals": {"cost": 1.0, "est_to_go": 0.5}, "ladder": ladder,
                      "repo": "demo", "mode": ("default", "ask", "dnd", "yolo")[i % 4], "skipper": i % 2 == 0})
    # ship 0 carries an open ask's flag, a parked step begun early (a broken elbow) and a blocked planned step
    ships[0]["milestones"] = [{"name": "S3 lands", "on": now + 7200, "open": 2}]
    ships[0]["bars"][1]["flags"] = ["D2"]
    ships[0]["bars"][2].update(parked_at=now - 600, status="parked", started=now - 900)   # begun before s1 ends: a broken elbow
    ships[0]["bars"][3].update(blockers=["D2"], start=now - 7200)
    ships[0]["totals"]["open_asks"] = 1
    # a zone the test's browser is not in (board-fixes): every time the page shows reads it
    out = {"kind": "overview", "as_of": now, "host": "laptop", "tz": "Pacific/Chatham", "columns": columns, "timeline": ships,
           "queue": {"docs": docs, "groups": groups}, "later": [],
           "header": {"needs_owner": len(cards), "owner": "Sam", "today_cost": 1.2, "week": "week 37% used",
                      "ratio": 0.0166, "sheep": "sheep: paused until 18:00", "talk": "talk: not listening", "stalled": 0}}
    if len(sys.argv) > 2 and sys.argv[2] == "s6":
        for d_i, g in enumerate(docs):
            g["worktree"] = "wt"
            g["rel"] = "docs/d%d.md" % d_i
        for c in cards:
            if c.get("kind") == "ask":
                c["line"] = 12
                c["hash"] = "h-" + c["item"]
            elif c.get("kind") == "pr":
                c["hash"] = "h-pr1"
        vs_card = {"column": own, "kind": "waiting", "key": "wait-vs", "title": "Session at prompt", "repo": "demo",
                   "url": "vscode://file/workspace/demo", "hash": "h-vs"}
        columns[0]["cards"].append(vs_card)
        groups.append(["unstick", ["wait-vs"]])
        out["header"]["needs_owner"] = len(columns[0]["cards"])
        sk_ask = ask(own, "demo@claude/laptop/2026-11-02-sk:docs/sk.md", "D1", "Rotate the runner pool?", "safe", "", "A", now, 9)
        sk_ask.update(doc="demo@claude/laptop/2026-11-02-sk:docs/sk.md", doc_title="Runner pool", branch="claude/laptop/2026-11-02-sk",
                      rel="docs/sk.md", worktree="wt", line=19, hash="h-sk1", ship_id="ship0", ship="ship 0", task="s1",
                      status="escalated to you", opened=now - 900)
        out["skippers"] = [
            {"scope": "alpha", "host": "laptop", "login": "—", "model": "opus 5.5", "mode": "auto", "typed": False,
             "lease": None, "gen": 2, "health": "wontstart", "why": "3 failed starts in a row — quota exhausted",
             "ctx": None, "age": "—", "age_h": 0, "session": None, "ships": [], "asks": [],
             "updates": [["08:10", "failed: quota exhausted"], ["08:05", "failed: quota exhausted"]]},
            {"scope": "beta", "host": "laptop", "login": "acct-a", "model": "opus 5.5", "mode": "dnd", "typed": False,
             "lease": [4, 15], "gen": 5, "health": "deaf", "why": "ship0 s1 unanswered for 22m",
             "ctx": [162, 180], "age": "5h 30m", "age_h": 5.5, "session": "sess-beta-1111",
             "ships": [["ship0", "ship 0", "s1 running · 0/4 built"]], "asks": [sk_ask],
             "updates": [["09:15", "escalated docs/sk.md#D1 to you"], ["09:02", "ship0 s1: running checks"],
                         ["08:50", "answered s0 docs/a.md#D1"], ["08:40", "ship0 acquired"], ["08:12", "launched"]]},
            {"scope": "gamma", "host": "node-1", "login": "acct-b", "model": "opus 5.5", "mode": "yolo", "typed": False,
             "lease": [12, 15], "gen": 1, "health": "context", "why": "188k tokens — rotates at its first quiet pass",
             "ctx": [188, 180], "age": "7h 15m", "age_h": 7.25, "session": "sess-gamma-2222",
             "ships": [["ship1", "ship 1", "s1 running · 1/4 built"]], "asks": [],
             "updates": [["09:10", "ship1 s1: compiling"]]},
            {"scope": "delta", "host": "laptop", "login": "—", "model": "opus 5.5", "mode": "auto", "typed": True,
             "lease": None, "gen": 0, "health": "quiet", "why": "idle 35m",
             "ctx": [48, 180], "age": "—", "age_h": 0, "session": "sess-delta-3333", "ships": [], "asks": [],
             "updates": [["08:30", "s2: waiting"]]},
            {"scope": "epsilon", "host": "laptop", "login": "acct-c", "model": "opus 5.5", "mode": "auto", "typed": False,
             "lease": [14, 15], "gen": 3, "health": "live", "why": "",
             "ctx": [64, 180], "age": "1h 20m", "age_h": 1.33, "session": "sess-eps-4444",
             "ships": [["ship2", "ship 2", "s2 running · 2/4 built"]], "asks": [],
             "updates": [["09:18", "ship2 s2: green"]]},
        ]
        out["days"] = []
        for i in range(7):
            d_str = "2026-10-%02d" % (27 + i) if 27 + i <= 31 else "2026-11-%02d" % (27 + i - 31)
            lbl = ["Tue 27 Oct", "Wed 28 Oct", "Thu 29 Oct", "Fri 30 Oct", "Sat 31 Oct", "Sun 1 Nov", "Mon 2 Nov"][i]
            lbl_nx = ["Wed 28 Oct", "Thu 29 Oct", "Fri 30 Oct", "Sat 31 Oct", "Sun 1 Nov", "Mon 2 Nov", "Tue 3 Nov"][i]
            busy = (i == 6)
            landed = [
                {"ship": "ship0", "ship_name": "ship 0", "repo": "demo", "kind": "pr", "what": "#401", "url": "https://example.invalid/pr/401", "step": "s1", "t": "11:20"},
                {"ship": "ship1", "ship_name": "ship 1", "repo": "demo", "kind": "pr", "what": "#402", "url": "https://example.invalid/pr/402", "step": "s2", "t": "10:05"},
                {"ship": None, "ship_name": None, "repo": "demo", "kind": "branch", "what": "tidy-docs", "url": None, "step": "autofinished", "t": "09:12"},
            ] if busy else ([{"ship": "ship0", "ship_name": "ship 0", "repo": "demo", "kind": "pr", "what": "#390", "url": "https://example.invalid/pr/390", "step": "s0", "t": "14:00"}] if i == 5 else [])
            evs = [
                {"t": "11:10", "who": "you", "doc": "docs/d0.md", "d": "1", "q": "Which road?", "pick": "A", "text": "A — fast"},
                {"t": "10:40", "who": "auto", "doc": "docs/d2.md", "d": "1", "q": "Safe flag?", "pick": "A", "text": "A"},
                {"t": "09:50", "who": "dnd", "doc": "docs/d4.md", "d": "1", "q": "One-way cut?", "pick": "B", "text": "B"},
                {"t": "08:30", "who": "yolo", "doc": "docs/d1.md", "d": "1", "q": "Held budget?", "pick": "A", "text": "A"},
            ] if busy else [{"t": "12:00", "who": "auto", "doc": "docs/d2.md", "d": "2", "q": "Quiet pick?", "pick": "C", "text": "C"}]
            fin = [{"ship": "ship 0", "ship_id": "ship0", "step": "s0", "title": "step 0", "t": "11:00"}] if busy else []
            sp = {"ship0": 1.8, "ship1": 0.9, "loose": 0.3} if busy else {"ship0": 0.4}
            out["days"].append({
                "date": d_str, "label": lbl, "today": i == 6, "wd": ["Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Monday"][i],
                "range": "%s, 07:00 → %s 07:00" % (lbl, lbl_nx), "landed": landed, "finished": fin,
                "ships_done": 1 if busy else 0, "events": evs, "spend": sp, "ship_names": {"ship0": "ship 0", "ship1": "ship 1"},
            })
        # the day report (issue loop S16): an unread day and a shown one, in the shape dayview gives
        counted = lambda n, c: {"sessions": n, "cost_text": c}
        out["day_report"] = {"state": "ok", "why": "", "url": "https://example.invalid/day", "days": [
            {"day": "2026-11-01", "unread": "no report was written for this day on this Mac"},
            {"day": "2026-11-02", "weekday": "Monday", "tz": "San Francisco", "made": "07:05 on 03 Nov", "usage": {"state": "partial", "not_read": ["mac-b"]},
             "sources": [{"name": "usage on mac-a", "state": "ok", "detail": "2 files"}, {"name": "usage on mac-b", "state": "unread", "detail": "no day file"}],
             "counts": {"owner": 1, "dispatched": 1, "unstated": 0, "needs": 1, "confidential": 2, "guarded": 1},
             "spend": {"all": "at least $19.50 ($0.78 effective)", "owner": "$5.00 ($0.20 effective)", "dispatched": "$12.50 ($0.50 effective)", "list": {"all": 19.5, "owner": 5, "dispatched": 12.5}},
             "tools": {"sessions": 1, "calls": 3, "cost_text": "$0.10 ($0.0040 effective)"}, "confidential": counted(2, "$7.00 ($0.28 effective)"),
             "guarded": counted(1, "$2.00 ($0.080 effective)"), "unread_held": counted(0, "$0.00"),
             "needs": [{"text": "build-asks: waits for your answer", "detail": "a hand-off", "pr_url": "https://github.com/acme/demo/pull/9"}],
             "owner": [{"name": "Look at the board's clock", "repo": "demo", "host": "mac-a", "start": "10:00", "end": "10:40", "cost_text": "$5.00 ($0.20 effective)", "state": "done", "outcome": "no branch", "started": ["d1"]}],
             "dispatched": [{"id": "d1", "name": "fix-bl-bug-42-the_long_unbroken_topic_name_held_in_one_piece_here", "reason": {"kind": "fix", "ref": "#42", "text": "a clock reads the wrong zone", "by": "the backlog"},
                             "repo": "demo", "host": "mac-a", "login": "acct-a", "start": "11:00", "end": "12:00", "cost_text": "$12.50 ($0.50 effective)", "state": "landed", "outcome": "landed acme/demo#7", "pr": "acme/demo#7", "pr_url": "https://github.com/acme/demo/pull/7"}],
             "fixed": {"headline": "Fixed unattended 1 of 2 issues; last week 3 of 4", "rows": [
                 {"kind": "issue", "ref": "acme/logbook#42", "title": "Fix the clock", "road": "backlog", "landing": "unattended", "pr_url": "https://github.com/acme/demo/pull/7"},
                 {"kind": "todo moved", "ref": "demo: TODO.md " + "[clock-moved]", "title": "Clock <b>markup</b>", "road": "session", "landing": "typed"}]},
             "machine_open": {"state": "ok", "count": 2, "confidential": 1, "guarded": 0, "unread_held": 0, "rows": [
                 {"ref": "acme/logbook#77", "class": "S1", "kind": "run gone or failed (S1)", "title": "stall on mac-a: clock <b>markup</b> · S1 gone", "opened": "09:15"}]},
             "backlog": {"state": "ok", "why": "", "days": 14, "hidden": 1, "filer_state": "ok", "filer_why": "", "repos": [
                 {"repo": "demo", "line": "demo: 90 takeable live, bound 40 · 14 days: 99 filed, 33 fixed, 0 forgotten · latent 600 · held 165 · <b>markup</b>",
                  "state": "ok", "armed": True, "days": 14, "live": 90, "bound": 40, "fixed": 33, "over": 50, "over_twice": False,
                  "latent": 600, "held": 165, "unsorted": 0, "filed": 99, "forgotten": 0, "unread": "", "as_of": "23:10", "stale": False,
                  "filer": {"state": "ok", "line": "filer (14 days): not_here 3 (host 1, landed 2, brief 0) · own-diff B 4 · comment-left 1 · unfixed refusals 1 of 2",
                            "not_here": {"host": 1, "landed": 2, "brief": 0}, "own_diff_b": 4, "comment_left": 1, "refusals": 2, "unfixed_refusals": 1, "unread_refusals": 0}}]},
             "logbook": {"opened": {"count": 3, "labels": {"bug": 2}}, "closed": {"count": 1, "labels": {"stall": 1}}, "open": {"count": 61}}},
        ]}
    return out
if __name__ == "__main__":
    print(json.dumps(state(g8=len(sys.argv) > 2 and sys.argv[2] == "g8")))
PY
python3 "$T/fixture.py" "$B" > "$T/state.json" || { echo "  FAIL the fixture does not build"; exit 1; }
python3 "$T/fixture.py" "$B" g8 > "$T/state-g8.json" || { echo "  FAIL the G8 fixture does not build"; exit 1; }
python3 "$T/fixture.py" "$B" s6 > "$T/state-s6.json" || { echo "  FAIL the S6 fixture does not build"; exit 1; }

echo "the day report on the board (the issue loop's S16): day-report's report.json through dayview"
# the public twin carries helm without plumb's day-report (not yet published): nothing to read it with there
if [ -f "$B/../../plumb/bin/day-report" ]; then python3 "$TD/day_view_cases.py" "$T" "$B" || fails=$((fails+1))
else echo "  SKIP the day report cases: plumb's day-report is not in this tree"; fi

echo "Decide identity and regrouping, without a browser or socket"
KDC_JS=$(python3 -c 'import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import helmlib; p=helmlib.peer("keel"); print(Path(p).parent.parent / "ui/decision.js" if p else "")' "$B")
node - "$B/board.js" "$KDC_JS" <<'JS' || fails=$((fails+1))
const assert = require('node:assert/strict'), fs = require('node:fs'), vm = require('node:vm');
const source = fs.readFileSync(process.argv[2], 'utf8');
function board() {
  const cards = [], docs = [], store = {}, fields = {}, writes = [], rows = [];
  const sheet = { innerHTML: '', classList: { add() {} } };
  const state = { columns: [{ name: 'Owner', cards }], queue: { docs } };
  const document = {
    activeElement: null,
    getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : fields[id]; },
    querySelector() { return sheet; },
    querySelectorAll() { return rows; },
    addEventListener() {}
  };
  function add(rel, ship) {
    const key = 'demo@claude/test:docs/' + rel + '.md';
    const c = { key: key + '#D1', item: 'D1', title: rel, tier: 'safe', rec: 'A', recommended: 'A', options: [['A', 'fast'], ['B', 'safe']], step_waits: ['S4'] };
    const d = { key, title: rel, ship: 'Board refresh', ship_id: ship, mode: 'ask', rank: 0, items: [c.key] };
    cards.push(c); docs.push(d); return { c, d };
  }
  add('ab', 'alpha'); add('bA', 'beta'); add('mate', 'alpha');
  const window = {};
  vm.runInNewContext(source.replace('  var kdc =',
    '  refresh = function () {}; B.test = { V, takeIrr, tierOf, docActs, setController(k) { kdc = k; }, qidOf, dqHTML, docBlock, batchBlock, feedbackHTML, writeDrafts, modeOf: docMode, putMode, yoloSheet: docYoloSheet, docGroups, docMeta }; return; var kdc ='),
    { window, document, URLSearchParams, location: { search: '' }, localStorage: {
      getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; }
    } });
  const H = window.HELM, t = H.test;
  // Work on the snapshot the production code parsed, as a poll and the controller do.
  const snap = H.S();
  H.draft = (doc, item, text) => writes.push([doc, item, text]);
  return { t, store, fields, writes, rows, sheet, window, document, docs: snap.queue.docs, cards: snap.columns[0].cards };
}
let failed = 0;
function test(name, f) { try { f(); console.log('  ok   ' + name); } catch (e) { failed++; console.error('  FAIL ' + name + ': ' + e.message); } }
test('bulk irreversible checkbox acceptance uses keel and retains confirmation only for the same hash, tier and class', () => {
  if (!process.argv[3]) { console.log('  SKIP no keel controller'); return; }
  const b = board(), { t, fields, rows, writes } = b, d = b.docs[0], c = b.cards[0], id = t.qidOf(c);
  Object.assign(c, { pick_mode: 'any', rec: 'A + C', recommended: 'A + C', tier: ['irreversible', ''], hash: '1111111111111111',
    options: [['A', 'alerts'], ['B', 'notes'], ['C', 'reports']] });
  const classes = new Set(), section = { dataset: { id, doc: d.key, k: c.key, pick: 'any', shape: 'new',
    rec: c.rec, tier: 'irreversible', cls: '', hash: c.hash }, classList: {
      contains(v) { return classes.has(v); }, toggle(v, on) { if (on) classes.add(v); else classes.delete(v); }
    } };
  const confirm = { innerHTML: '' }, buttons = ['A', 'B', 'C', 'none'].map(letter => {
    const selected = new Set(), text = { textContent: '' }, mark = { title: '', querySelector() { return text; } };
    return { dataset: letter === 'none' ? { none: '1' } : { letter }, classList: {
      contains(v) { return selected.has(v); }, toggle(v, on) { if (on) selected.add(v); else selected.delete(v); }
    }, querySelector(sel) { return sel === '.box' ? mark : null; } };
  });
  section.querySelectorAll = sel => sel === 'button.opt.chk' ? buttons : sel === 'button.opt[data-letter]' ? buttons.slice(0, 3) : [];
  section.querySelector = sel => sel === '.confirm' ? confirm : sel === 'button.opt[data-none]' ? buttons[3] : sel.endsWith(' .ot') ? { textContent: 'an option' } : null;
  rows.push(section); fields['card-' + id] = section; fields['ans-' + id] = { value: '', defaultValue: '' };
  vm.runInNewContext(fs.readFileSync(process.argv[3], 'utf8'), {
    window: b.window, document: b.document, localStorage: { getItem() { return null; } }, setTimeout() {}
  });
  const k = b.window.KDC;
  t.setController(k); k.init({ changed: t.writeDrafts });
  // a one-way confirm pending on a question the bulk take leaves alone stays pending (round 1's verified finding)
  k.pending = { id: 'q-other', letter: 'B', rec: false };
  t.V.irr[d.key] = { keys: [c.key] }; t.takeIrr(d.key);
  assert.equal(k.pending && k.pending.id, 'q-other');
  assert.equal(fields['ans-' + id].value, '= recommended'); assert.equal(section.dataset.confirmed, '1');
  assert.deepEqual(writes[0], [d.key, 'D1', '= recommended']);
  assert.match(t.dqHTML(d, c), /data-confirmed="1"/);
  assert.equal(k.pick(section, 'B'), 'ticked'); assert.equal(k.pending, null);
  assert.equal(fields['ans-' + id].value, 'A + B + C');
  for (const change of [{ hash: '2222222222222222' }, { hash: '' }, { tier: ['held', 'money'] }, { tier: ['irreversible', 'changed'] }]) {
    assert.doesNotMatch(t.dqHTML(d, { ...c, ...change }), /data-confirmed=/);
  }
  section.dataset.hash = '';
  assert.doesNotMatch(t.dqHTML(d, { ...c, hash: '' }), /data-confirmed=/);
});
test('pick-any dqHTML marks set and none drafts on options without leaking into the free textarea', () => {
  const { t, docs, cards, store } = board(), d = docs[0], c = cards[0];
  Object.assign(c, { pick_mode: 'any', options: [['A', 'alerts'], ['B', 'notes'], ['C', 'reports']],
    tier: ['safe', ''], rec: 'A + C', recommended: 'A + C', hash: '1111111111111111' });
  const render = (text, rec) => {
    if (rec !== undefined) c.rec = c.recommended = rec;
    store['helm-drafts'] = JSON.stringify({ [d.key]: { D1: { text } } });
    return t.dqHTML(d, c);
  };
  for (const [text, rec, wantOpts, wantNone] of [
    ['A + C', 'A + C', 2, false],
    ['none', 'A + C', 0, true],
    ['= recommended', 'A + C', 2, false],
    ['= recommended', 'none', 0, true],
  ]) {
    const html = render(text, rec);
    assert.doesNotMatch(html, /class="opt free pick"/, text);
    assert.match(html, /<textarea id="free-[^"]+"[^>]*><\/textarea>/, text);
    const letterPicks = (html.match(/<button type="button" class="opt chk(?: rec)? pick" data-letter=/g) || []).length;
    assert.equal(letterPicks, wantOpts, text);
    assert.equal(/class="opt chk none(?: rec)? pick" data-none="1"/.test(html), wantNone, text);
    assert.equal((html.match(/title="Ticked"/g) || []).length, wantOpts + (wantNone ? 1 : 0), text);
  }
  const freeHtml = render('neither fits', 'A + C');
  assert.match(freeHtml, /class="opt free pick"/);
  assert.match(freeHtml, /<textarea id="free-[^"]+"[^>]*>neither fits<\/textarea>/);
  assert.doesNotMatch(freeHtml, /<button type="button" class="opt chk[^"]*pick"/);
});
test('pending one-way confirmation cancels when pick_mode, hash, tier or class moves across a poll', () => {
  if (!process.argv[3]) { console.log('  SKIP no keel controller'); return; }
  function runCase(initialCard, nextCard, pickArg, pickHow) {
    const cards = [Object.assign({ key: 'demo@claude/test:docs/a.md#D1', item: 'D1', title: 'a',
      options: [['A', 'alerts'], ['B', 'notes'], ['C', 'reports']], recommended: 'A', rec: 'A' }, initialCard)];
    const docs = [{ key: 'demo@claude/test:docs/a.md', title: 'a', mode: 'ask', rank: 0, items: [cards[0].key] }];
    const state = { columns: [{ name: 'Owner', cards }], queue: { docs } };
    const fields = {}, cl = { remove() {}, add() {}, toggle() {} }, store = {};
    const makeSection = (c, id) => {
      const classes = new Set(), tier = Array.isArray(c.tier) ? c.tier[0] : c.tier, cls = Array.isArray(c.tier) ? c.tier[1] : (c.cls || '');
      const confirm = { innerHTML: '', querySelector() { return null; } };
      const ds = { id, doc: docs[0].key, k: c.key, shape: 'new', rec: c.rec || '', tier, cls };
      if (c.pick_mode === 'any') ds.pick = 'any';
      const sec = {
        id: 'card-' + id, dataset: ds,
        classList: { contains(v) { return classes.has(v); }, toggle(v, on) { if (on) classes.add(v); else classes.delete(v); }, add(v) { classes.add(v); }, remove(v) { classes.delete(v); } },
        querySelector(sel) {
          if (sel === '.confirm') return confirm;
          if (sel === '.confirm .btns') return null;
          if (sel === 'button.opt[data-none]') return c.pick_mode === 'any' ? { classList: cl } : null;
          if (/^button\.opt\[data-letter="[A-C]"\]/.test(sel)) return { textContent: 'opt', classList: cl };
          return null;
        },
        querySelectorAll(sel) {
          if (sel === 'button.opt[data-letter]') return ['A', 'B', 'C'].map(letter => ({ dataset: { letter }, classList: cl }));
          return [];
        },
        getClientRects() { return [{}]; }
      };
      return sec;
    };
    let curSec = null;
    const document = {
      body: { dataset: {}, classList: cl }, documentElement: { dataset: {} }, activeElement: null,
      getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : fields[id] || null; },
      querySelector() { return { classList: cl, innerHTML: '', addEventListener() {} }; },
      querySelectorAll(sel) { return sel === '#main .dq[data-item]' || sel === '.dq[data-item]' ? (curSec ? [curSec] : []) : []; },
      addEventListener() {}
    };
    const window = {};
    vm.runInNewContext(fs.readFileSync(process.argv[3], 'utf8'), {
      window, document, localStorage: { getItem() { return null; } }, setTimeout() {}
    });
    const patched = source
      .replace('  function render() {', '  function render() { return; }\n  function _origRender() {')
      .replace("  addEventListener('resize', function () {", "  B.test = { qidOf, kstate, afterRender, S: function () { return S; } }; savebar = function () {}; return; addEventListener('resize', function () {");
    vm.runInNewContext(patched, {
      window, document, innerWidth: 1440, URLSearchParams, location: { search: '' }, history: { replaceState() {} }, scrollTo() {}, Date, setTimeout() {}, clearTimeout() {},
      localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
    });
    const H = window.HELM, k = window.KDC, id = H.test.qidOf(cards[0]);
    curSec = makeSection(cards[0], id);
    fields['card-' + id] = curSec;
    fields['ans-' + id] = { value: '', defaultValue: '' };
    assert.equal(k.pick(curSec, pickArg, pickHow), 'confirm');
    const ks = H.test.kstate();
    Object.assign(H.S().columns[0].cards[0], nextCard);
    if ('hash' in nextCard && nextCard.hash === undefined) delete H.S().columns[0].cards[0].hash;
    if ('pick_mode' in nextCard && nextCard.pick_mode === undefined) delete H.S().columns[0].cards[0].pick_mode;
    curSec = makeSection(H.S().columns[0].cards[0], id);
    fields['card-' + id] = curSec;
    H.test.afterRender(ks);
    return k.pending;
  }
  // Same pick_mode, hash, tier and class keeps pending confirmation alive
  assert.ok(runCase({ pick_mode: 'any', hash: '1111111111111111', tier: ['irreversible', ''] }, {}, 'A'));
  // Removing pick_mode: 'any' cancels even when tier/hash also move
  assert.equal(runCase({ pick_mode: 'any', hash: '1111111111111111', tier: ['irreversible', ''] }, { pick_mode: undefined, hash: '2222222222222222', tier: ['held', 'money'] }, 'A'), null);
  // Dropping hash on Pick: any cancels
  assert.equal(runCase({ pick_mode: 'any', hash: '1111111111111111', tier: ['irreversible', ''] }, { hash: undefined }, 'A'), null);
  // Single-pick letter hash or tier/cls change cancels
  assert.equal(runCase({ hash: '1111111111111111', tier: ['irreversible', ''] }, { hash: '2222222222222222' }, 'A'), null);
  assert.equal(runCase({ hash: '1111111111111111', tier: ['irreversible', ''] }, { tier: ['held', 'money'] }, 'A'), null);
  // Single-pick R tier/cls change cancels
  assert.equal(runCase({ hash: '1111111111111111', tier: ['irreversible', ''] }, { tier: ['held', 'money'] }, 'A', { rec: true }), null);
});
test('pick-any tierOf reads sets and none, flags None, counts safe Accept all, strips Pick: any and stops yolo on no set', () => {
  const { t, docs, cards, sheet } = board(), d = docs[0], c = cards[0];
  Object.assign(c, { pick_mode: 'any', options: [['A', 'alerts'], ['B', 'notes'], ['C', 'reports']],
    tier: ['safe', ''], rec: 'none', recommended: 'none', hash: '1111111111111111',
    section: { item: '- **D1 — alerts**\n  Keep quiet.\n  Pick: any\n  Reversible: yes\n  ➤ Recommended: none' } });
  assert.deepEqual({ ...t.tierOf(c) }, { tier: 'safe', cls: '', rec: 'none' });
  assert.deepEqual({ ...t.tierOf({ ...c, rec: 'A + C' }) }, { tier: 'safe', cls: '', rec: 'A + C' });
  assert.equal(t.tierOf({ ...c, rec: 'A + Z' }).rec, '');
  assert.equal(t.tierOf({ ...c, rec: 'A + A' }).rec, '');
  assert.equal(t.tierOf({ ...c, options: [] }).rec, '');
  const html = t.dqHTML(d, c);
  assert.match(html, /class="opt chk none rec" data-none="1"/);
  assert.match(html, /data-act="rec"/);
  assert.ok(!html.includes('Pick: any'), html);
  assert.match(t.docActs(d), /Take 1 safe/);
  Object.assign(c, { tier: ['yours', 'no set'], rec: '', recommended: 'whichever fits' });
  assert.deepEqual({ ...t.tierOf(c) }, { tier: 'yours', cls: 'no set', rec: '' });
  t.yoloSheet(d);
  assert.match(sheet.innerHTML, /It takes nothing while.*D1 \(no set\)/);
});
test('each grouped or single-question doc has one labelled feedback box, outside its decisions, with escaped draft text', () => {
  const { t, docs, store } = board(), d = docs[0];
  store['helm-drafts'] = JSON.stringify({ [d.key]: { feedback: { text: '</textarea><script>hello</script>' } } });
  [t.docBlock(d), t.batchBlock([d], 'sample')].forEach(html => {
    assert.equal((html.match(/data-feedback=/g) || []).length, 1);
    assert.ok(html.includes('Open feedback'));
    assert.ok(html.includes('&lt;/textarea&gt;&lt;script&gt;hello&lt;/script&gt;'));
    const id = /<label for="([^"]+)"/.exec(html)[1];
    assert.ok(html.includes('<textarea id="' + id + '"'));
  });
  // a doc with no draft is folded at rest: one button, no box (the finish review, 2026-11-29: G8's height)
  const folded = t.feedbackHTML(docs[1]);
  assert.ok(folded.includes('data-act="feedback"') && !folded.includes('<textarea'), folded);
  store['helm-drafts'] = JSON.stringify({ [d.key]: { feedback: { text: 'a' } }, [docs[1].key]: { feedback: { text: 'b' } } });
  assert.notEqual(t.feedbackHTML(docs[0]).match(/id="([^"]+)"/)[1], t.feedbackHTML(docs[1]).match(/id="([^"]+)"/)[1]);
});
test('colliding old hashes keep distinct question, answer and free-text IDs; writing B affects its own draft', () => {
  const { t, docs, cards, rows, fields, writes } = board();
  const ids = cards.map(c => t.qidOf(c));
  assert.equal(new Set(ids).size, 3);
  ['a/b', 'a_b', '\u{1f680}', '\ud83d', '\ude80'].forEach(key => ids.push(t.qidOf({ key })));
  assert.equal(new Set(ids).size, ids.length);
  docs.forEach((d, i) => {
    const html = t.dqHTML(d, cards[i]), id = /id="ans-([^"]+)"/.exec(html)[1];
    assert.equal(id, ids[i]);
    assert.ok(html.includes('id="free-' + id + '"'));
    fields['ans-' + id] = { value: i === 1 ? 'B' : '' };
    rows.push({ dataset: { doc: d.key, k: cards[i].key, id } });
  });
  t.writeDrafts();
  assert.deepEqual(writes, [[docs[1].key, 'D1', 'B']]);
});
test('equal ship titles have independent modes; docs of the same ship share its mode and yolo confirmation', () => {
  const { t, docs, cards, store, sheet } = board();
  cards.forEach(c => { c.tier = 'held'; c.cls = 'money'; });
  t.putMode(docs[1], 'yolo');
  assert.deepEqual(Array.from(docs, d => t.modeOf(d)), ['ask', 'yolo', 'ask']);
  t.putMode(docs[0], 'auto');
  assert.deepEqual(Array.from(docs, d => t.modeOf(d)), ['auto', 'yolo', 'auto']);
  t.yoloSheet(docs[0]);
  assert.ok(sheet.innerHTML.includes('ab · D1') && sheet.innerHTML.includes('mate · D1'));
  assert.ok(!sheet.innerHTML.includes('bA · D1'));
  delete docs[0].ship_id; delete docs[1].ship_id;
  store['helm-modes'] = JSON.stringify({ 'ship:Board refresh': 'yolo' });
  assert.deepEqual(Array.from(docs, d => t.modeOf(d)), ['ask', 'ask', 'ask']);
});
test('an unlisted ship\'s yolo confirm lists only its docs in the clicked doc\'s mode, the ones the pick will take (the fix round\'s review)', () => {
  const { t, docs, cards, sheet } = board();
  cards.forEach(c => { c.tier = 'held'; c.cls = 'money'; });
  docs[2].mode = 'dnd';   // the ship's other doc, its branch set apart with helm mode --branch
  t.yoloSheet(docs[0]);
  assert.ok(sheet.innerHTML.includes('ab · D1') && !sheet.innerHTML.includes('mate · D1'), sheet.innerHTML);
  assert.ok(sheet.innerHTML.includes('every doc of this ship now in ask'));
  t.putMode(docs[0], 'yolo');
  assert.deepEqual(Array.from(docs, d => t.modeOf(d)), ['yolo', 'ask', 'dnd']);   // what the confirm left out stays where it was
});
test('priority follows owed blockers after modes and picks, then the remaining irreversible or held decisions', () => {
  const { t, docs, cards, store } = board(), d = docs[0];
  const irr = { ...cards[0], key: d.key + '#D2', item: 'D2', tier: 'irreversible', step_waits: [] };
  cards.push(irr); d.items.push(irr.key);
  const group = () => t.docGroups().find(g => g[3].includes(d))[0];
  assert.equal(group(), 'waits');
  assert.ok(t.docMeta(d).includes('S4 waits on D1'));
  t.putMode(d, 'auto'); assert.equal(group(), 'oneway');
  assert.ok(!t.docMeta(d).includes('S4 waits on D1'));
  t.putMode(d, 'dnd'); assert.equal(group(), 'rest');
  t.putMode(d, 'ask');
  // a pick not yet saved keeps its doc where it was drawn (the owner, 2026-12-13: "the doc should stay ... so I can
  // change the answers before saving"): a picked blocker still groups its doc as waiting, in every mode
  store['helm-drafts'] = JSON.stringify({ [d.key]: { D1: { text: 'B' } } });
  assert.equal(group(), 'waits');
  irr.tier = 'held'; t.putMode(d, 'dnd'); assert.equal(group(), 'waits');
  t.putMode(d, 'yolo'); assert.equal(group(), 'waits');
  t.putMode(d, 'ask'); delete cards[0].step_waits;
  assert.equal(group(), 'oneway'); // rank 0 in the poll cannot keep a settled blocker alive
});
test('a trade-offs table folds into its options, never into the context line as raw pipes (helm-tradeoffs)', () => {
  const { t, docs, cards } = board(), c = cards[0];
  c.section = { item: '- **D1 — Which road**\n  - A — fast\n  - B — safe\n\n  | | Gets | Costs or risks | Outcome when |\n  | --- | --- | --- | --- |\n' +
    '  | A | one loop | `ride` moves | S4 |\n  | B | nothing | two roads | never |\n\n  Reversible: no\n\n  ➤ Recommended: A' };
  c.tradeoffs = { A: [['Gets', 'one loop', false], ['Costs or risks', '`ride` moves', false], ['Outcome when', 'S4', true]], B: [['Gets', 'nothing', false]] };
  const html = t.dqHTML(docs[0], c);
  assert.ok(!html.includes('| ---') && !html.includes('| Gets'), html);
  const a = /data-letter="A"[\s\S]*?<\/button>/.exec(html)[0], b = /data-letter="B"[\s\S]*?<\/button>/.exec(html)[0];
  assert.ok(a.includes('<span class="tro">') && a.includes('<span class="trl">Gets</span><span class="trv">one loop</span>'), a);
  assert.ok(a.includes('<span class="trc when"><span class="trl">Outcome when</span><span class="trv">S4</span>') && a.includes('<code>ride</code>'), a);
  assert.ok(b.includes('<span class="trv">nothing</span>') && !b.includes('one loop'), b);
  delete c.tradeoffs;   // a card from a poll before the field, or a table that did not fold: no row, and the table stays in the context line
  const old = t.dqHTML(docs[0], c);
  assert.ok(!old.includes('class="tro"') && old.includes('| Gets'), old);
  c.options = []; c.section = { item: '- **D1 — Which road**\n  | Option | Gets | Costs |\n  | --- | --- | --- |\n  | A — fast | one loop | moves |\n  | B — safe | nothing | two roads |' };
  assert.ok(t.dqHTML(docs[0], c).includes('A — fast'), 'options written only as a table stay on the card');
});
test('a question whose filled box only a signed answer replaces draws why and its roads here, no control; with the token it is as ever (board-dead-reopened-asks)', () => {
  const { t, docs, cards, fields, store, window } = board(), d = docs[0], c = cards[0];
  d.course = 'https://example.invalid/course/ab';
  Object.assign(c, { tier: ['yours', 'reopened'], reopened: true, signed_only: false });
  const asEver = t.dqHTML(d, c);   // reopened with an emptied box: the room's answer is taken, so the options stand
  assert.ok(asEver.includes('data-letter="A"') && asEver.includes('id="free-') && asEver.includes(' data-item '), asEver);
  c.signed_only = true;
  store['helm-drafts'] = JSON.stringify({ [d.key]: { D1: { text: 'B' } } });
  const html = t.dqHTML(d, c);
  assert.ok(!/<button|<textarea|<input|data-item|class="opt/.test(html), html);
  assert.ok(html.includes('This board cannot answer it.'), html);
  assert.ok(html.includes('href="https://example.invalid/course/ab"') && html.includes('helm board --open') && html.includes('In chat: tell a session “ab.md D1”'), html);
  assert.ok(html.includes('You wrote here, not sent: <b>B</b>'), html);
  assert.ok(t.docBlock(d).includes('This board cannot answer it.'));
  assert.ok(!t.dqHTML({ ...d, course_from: 'claude/other' }, c).includes('Course page'), 'another branch\'s page answers another doc');
  assert.ok(!t.dqHTML({ ...d, course: undefined }, c).includes('Course page'));
  assert.equal(JSON.parse(store['helm-drafts'])[d.key].D1.text, 'B', 'the stored draft is kept');
  fields['helm-token'] = { getAttribute() { return 'tk'; } };
  assert.ok(t.dqHTML(d, c).includes('data-letter="A"'));
  store['helm-drafts'] = '{}';
  assert.equal(t.dqHTML(d, c), asEver);
});
test('a draft on a question this page cannot answer is neither counted nor sent by the room, and Copy still takes it; its peers are (board-dead-reopened-asks)', () => {
  const key = 'demo@claude/test:docs/h.md', sent = [];
  const mk = (it, more) => ({ key: key + '#' + it, item: it, tier: ['yours', 'reopened'], recommended: 'A', options: [['A', 'x'], ['B', 'y']], hash: 'h1', ...more });
  const state = { columns: [{ name: 'Owner', cards: [mk('D1', { signed_only: true }), mk('D2')] }], queue: { docs: [{ key, title: 'h', items: [key + '#D1', key + '#D2'], mode: 'ask' }] } };
  const store = {}, el = { classList: { add() {}, remove() {} }, textContent: '' }, window = {};
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { doSave, unsaved, savebar, copyLines }; lift = function () {}; reconcile = function (e, h) { e.innerHTML = h; }; render = function () {}; sendActions = function (e) { B.sent.push(e); }; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; }, querySelector() { return el; }, addEventListener() {} },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const H = window.HELM, open = () => JSON.stringify(H.test.unsaved(H.drafts(), H.saved()));
  H.sent = sent;
  const strip = () => { H.test.savebar(); return el.innerHTML; };
  H.draft(key, 'D1', 'A');
  assert.equal(open(), '{}');
  assert.ok(strip().includes('1 answer this board cannot send') && el.innerHTML.includes('data-act="copy"') && !el.innerHTML.includes('data-act="save"'), el.innerHTML);
  assert.equal(H.test.copyLines().lines.join(), key + ' D1: A');
  H.test.doSave(); assert.equal(sent.length, 0);
  H.draft(key, 'D2', 'B'); H.test.doSave();
  assert.deepEqual(sent.map(e => e.map(x => x.key)).flat().join(), key + '#D2');
  assert.equal(open(), '{}');
  assert.ok(strip().includes('1 answer this board cannot send') && el.innerHTML.includes('1 answer saved') && !el.innerHTML.includes('Nothing unsaved'), el.innerHTML);
  assert.equal(H.drafts()[key].D1.text, 'A', 'the words stay for Copy');
  H.token = 'tk'; assert.equal(open(), JSON.stringify({ [key]: ['D1', 'D2'] }));
  H.token = ''; H.S().columns[0].cards[1].signed_only = true;   // a poll locks the saved peer: nothing reads as unsaved
  assert.equal(open(), '{}');
  H.draft(key, 'D1', ''); H.draft(key, 'D2', ''); assert.equal(open(), '{}');
});
test('a card whose options are only a table says why it has no buttons (keel-table-options S4)', () => {
  const { t, docs, cards } = board(), c = cards[0], says = 'No buttons yet: its options are written as a table\'s rows. ' +
    'The author\'s hand-over is refused until they are bullets. Wait for the buttons, or answer in words.';
  const buttons = html => (html.match(/data-letter="/g) || []).length, asMain = change => {
    const plain = t.dqHTML(docs[0], Object.assign(c, change, { table_only: undefined }));
    return [plain, t.dqHTML(docs[0], Object.assign(c, { table_only: true }))];
  };
  const [drawn, flagged] = asMain({});   // options and the flag: the buttons stand
  assert.equal(flagged, drawn);
  assert.equal(buttons(flagged), 2);
  for (const recommended of ['A — one rule', '']) {
    const [plain, html] = asMain({ options: [], recommended });
    assert.ok(!plain.includes('No buttons yet'), plain);
    assert.ok(html.includes(says) && html.includes('<textarea id="free-') && buttons(html) === 0, html);
    assert.ok(html.indexOf(says) > html.indexOf('class="dq-t"') && html.indexOf(says) < html.indexOf('data-k="opts"'), html);
    assert.ok(html.includes(recommended ? 'Recommended: A — one rule<br>' : 'No recommended pick'), html);
  }
});
function storageBoard() {
  const store = {}, toast = { classList: { add() {}, remove() {} } };
  let refuse = '', copied = null;
  const window = {}, document = { getElementById() { return null; }, querySelector() { return toast; }, addEventListener() {} };
  vm.runInNewContext(source.replace('  /* ── the keys sheet',
    '  B.test = { doCopy, doSave, holds }; savebar = function () {}; render = function () {}; return; /* ── the keys sheet'), {
    window, document, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    navigator: { clipboard: { writeText(text) { copied = text; return { then(ok) { ok(); } }; } } },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { if (refuse === '*' || refuse === k) throw Error('full'); store[k] = v; } }
  });
  return { H: window.HELM, store, toast, refuse(k) { refuse = k; }, copy() { window.HELM.test.doCopy(); return copied; } };
}
test('after a kept A, refused edits copy B and its new peer; refused clears never resurrect A', () => {
  const b = storageBoard(), H = b.H;
  H.draft('doc', 'D1', 'A'); b.refuse('*');
  H.draft('doc', 'D1', 'B'); H.draft('doc', 'D2', 'C');
  assert.equal(JSON.parse(b.store['helm-drafts']).doc.D1.text, 'A');
  assert.equal(H.drafts().doc.D1.text, 'B');
  assert.equal(b.copy(), 'doc D1: B\ndoc D2: C');
  H.draft('doc', 'D1', ''); assert.equal(b.copy(), 'doc D2: C');
  H.draft('doc', 'D2', ''); assert.equal(b.copy(), '');
  assert.equal(Object.keys(H.drafts()).length, 0);
});
test('a refused first pick stays copyable; Save retries it and marks it saved only after storage recovers', () => {
  const b = storageBoard(), H = b.H;
  b.refuse('*'); H.draft('doc', 'D1', 'B');
  assert.equal(b.copy(), 'doc D1: B');
  H.test.doSave(); assert.equal(Object.keys(H.saved()).length, 0);
  assert.match(b.toast.textContent, /Save failed/);
  b.refuse(''); H.test.doSave();
  assert.equal(JSON.parse(b.store['helm-drafts']).doc.D1.text, 'B');
  assert.equal(H.saved().doc.items.D1, 'B'); assert.equal(H.unkept, false);
});
test('yolo\'s confirm lists an unmarked question whose recommendation is prose, which yolo takes (the landing\'s review)', () => {
  const { t, docs, cards, sheet } = board();
  Object.assign(cards[0], { tier: 'yours', cls: 'unmarked', rec: '', recommended: 'keep the current one', options: [] });
  t.yoloSheet(docs[0]);
  assert.ok(sheet.innerHTML.includes('ab · D1') && sheet.innerHTML.includes('keep the current one'), sheet.innerHTML);
});
test('a kept "= recommended" holds the hash it was taken on and goes when a poll moves it (the landing\'s review)', () => {
  const key = 'demo@claude/test:docs/h.md';
  const c = { key: key + '#D1', item: 'D1', tier: 'irreversible', rec: 'A', recommended: 'A', options: [['A', 'x'], ['B', 'y']], hash: 'h1' };
  const state = { columns: [{ name: 'Owner', cards: [c] }], queue: { docs: [{ key, title: 'h', items: [c.key], mode: 'ask' }] } };
  const store = {}, el = { classList: { add() {}, remove() {} } }, window = {};
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { voidRec }; savebar = function () {}; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; }, querySelector() { return el; }, addEventListener() {} },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const H = window.HELM;
  H.draft(key, 'D1', '= recommended');
  assert.equal(H.drafts()[key].D1.hash, 'h1');
  H.test.voidRec(); assert.equal(H.drafts()[key].D1.text, '= recommended');
  H.S().columns[0].cards[0].hash = 'h2'; H.test.voidRec();
  assert.equal((H.drafts()[key] || {}).D1, undefined);
  H.draft(key, 'D1', 'B'); H.test.voidRec(); assert.equal(H.drafts()[key].D1.text, 'B');
  // round 2: a tab on an older snapshot never voids a pick another tab took on a newer one; the next newer snapshot does
  H.S().as_of = 20; H.draft(key, 'D1', '= recommended');
  assert.equal(H.drafts()[key].D1.asof, 20);
  H.S().as_of = 10; H.S().columns[0].cards[0].hash = 'h1'; H.test.voidRec();
  assert.equal(H.drafts()[key].D1.text, '= recommended');
  H.S().as_of = 30; H.test.voidRec();
  assert.equal((H.drafts()[key] || {}).D1, undefined);
  // course-priority: a conditional is the owner's to take as written, so its kept R stays while the item is unchanged;
  // other yours (reopened) still drop it
  Object.assign(H.S().columns[0].cards[0], { tier: ['yours', 'conditional', 'reversible'], rec: '', recommended: 'A if the probe passes, else B' });
  H.S().as_of = 40; H.draft(key, 'D1', '= recommended');
  H.S().as_of = 50; H.test.voidRec();
  assert.equal(H.drafts()[key].D1.text, '= recommended');
  // a row with no third field (an older helmlib's) could not say: the R waits; a literal unmarked drops it
  H.S().columns[0].cards[0].tier = ['yours', 'conditional']; H.S().as_of = 52; H.test.voidRec();
  assert.equal(H.drafts()[key].D1.text, '= recommended');
  H.S().columns[0].cards[0].tier = ['yours', 'conditional', 'unmarked']; H.S().as_of = 54; H.test.voidRec();
  assert.equal((H.drafts()[key] || {}).D1, undefined);
  H.draft(key, 'D1', '= recommended');
  H.S().columns[0].cards[0].tier = ['yours', 'reopened']; H.S().as_of = 60; H.test.voidRec();
  assert.equal((H.drafts()[key] || {}).D1, undefined);
});
test('a voided "= recommended" that was Saved leaves helm-saved too, and says so (the S11 fix round, D1-A)', () => {
  const key = 'demo@claude/test:docs/h.md';
  const mk = (it) => ({ key: key + '#' + it, item: it, tier: 'irreversible', rec: 'A', recommended: 'A', options: [['A', 'x'], ['B', 'y']], hash: 'h1' });
  const c1 = mk('D1'), c2 = mk('D2');
  const state = { columns: [{ name: 'Owner', cards: [c1, c2] }], queue: { docs: [{ key, title: 'h', items: [c1.key, c2.key], mode: 'ask' }] } };
  const store = {}, el = { classList: { add() {}, remove() {} }, textContent: '' }, window = {};
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { voidRec, doSave, unsaved }; savebar = function () {}; render = function () {}; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; }, querySelector() { return el; }, addEventListener() {} },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const H = window.HELM, open = () => JSON.stringify(H.test.unsaved(H.drafts(), H.saved()));
  // the finding: R on D1, Saved, then the item's hash moves
  H.draft(key, 'D1', '= recommended'); H.test.doSave();
  assert.equal(H.saved()[key].items.D1, '= recommended'); assert.equal(open(), '{}');
  H.S().columns[0].cards[0].hash = 'h2'; H.test.voidRec();
  assert.equal(H.drafts()[key], undefined);
  assert.equal(H.saved()[key], undefined, JSON.stringify(H.saved()));
  assert.equal(JSON.parse(store['helm-saved'])[key], undefined);
  assert.equal(open(), '{}');
  assert.match(el.textContent, /^D1's text changed: your R on it was dropped$/);
  // a saved peer stays, its sig recomputed so the doc still reads saved
  H.S().columns[0].cards[0].hash = 'h1';
  H.draft(key, 'D1', '= recommended'); H.draft(key, 'D2', 'B'); H.test.doSave();
  H.S().columns[0].cards[0].hash = 'h3'; el.textContent = ''; H.test.voidRec();
  assert.equal(JSON.stringify(H.saved()[key].items), '{"D2":"B"}'); assert.equal(open(), '{}');
  assert.match(el.textContent, /D1's text changed/);
  // a real letter saved before an unsaved R stays the owner's and comes back as the pick (the landing review)
  H.draft(key, 'D1', 'B'); H.test.doSave();
  H.draft(key, 'D1', '= recommended'); H.S().columns[0].cards[0].hash = 'h4'; H.test.voidRec();
  assert.equal(H.saved()[key].items.D1, 'B'); assert.equal(H.drafts()[key].D1.text, 'B'); assert.equal(open(), '{}');
  assert.match(el.textContent, /^D1's text changed: your R on it was dropped; your saved B on D1 is back$/);
  // a question that became yours kept its text: the toast says so, not that its text changed
  H.draft(key, 'D1', '= recommended'); Object.assign(H.S().columns[0].cards[0], { tier: ['yours', 'reopened'] }); H.test.voidRec();
  assert.match(el.textContent, /^D1 is yours now \(reopened\): your R on it was dropped/);
  Object.assign(H.S().columns[0].cards[0], { tier: 'irreversible' });
  // two voided at once: one toast for both
  H.S().columns[0].cards[0].hash = 'h5'; H.S().columns[0].cards[1].hash = 'h5';
  H.draft(key, 'D1', '= recommended'); H.draft(key, 'D2', '= recommended'); H.test.doSave();
  H.S().columns[0].cards[0].hash = 'h6'; H.S().columns[0].cards[1].hash = 'h6'; H.test.voidRec();
  assert.equal(H.saved()[key], undefined); assert.equal(open(), '{}');
  assert.match(el.textContent, /^2 questions changed: your R on each was dropped$/);
});
test('a rung marks its card done only for its own item hash and an owner\'s Save the pass took (issues [donemap-hash], [page-rung-outcome])', () => {
  const key = 'demo@claude/d:docs/d.md';
  const c = { key: key + '#D1', item: 'D1', tier: ['yours', ''], options: [['A', 'x'], ['B', 'y']], hash: 'h1' };
  const d = { key, title: 'd', items: [c.key], mode: 'ask' };
  const state = { as_of: 10, columns: [{ name: 'Owner', cards: [c] }], queue: { docs: [d] } };
  const store = {}, el = { classList: { add() {}, remove() {} }, textContent: '' }, window = {};
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { stateOf, doneRung }; savebar = function () {}; render = function () {}; refresh = function () {}; openSheet = function () {}; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; }, querySelector() { return el; }, querySelectorAll() { return []; }, addEventListener() {} },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const H = window.HELM, t = H.test, C = H.S().columns[0].cards[0], D = H.S().queue.docs[0], now = Math.round(Date.now() / 1000);
  const put = (r) => { H.takeReceipts({ [r.id]: r }); };
  // a drained answer: done on the question it answered, owed once the question moved under the same Dn
  put({ id: 'ev-1', kind: 'answer', key: c.key, doc: key, state: 'pushed', hash: 'h1', at: now - 60 });
  assert.equal(t.stateOf(D, C), 'done');
  C.hash = 'h2'; assert.equal(t.stateOf(D, C), 'owed', 'a revised question is not answered by a receipt on the old one');
  C.hash = 'h1'; put({ id: 'ev-1', kind: 'answer', key: c.key, doc: key, state: 'pushed', at: now - 60 });   // no hash: a receipt from before
  assert.equal(t.stateOf(D, C), 'owed', 'a receipt with no hash matches no card');
  // a page Save: the owner's, the pass not heard from yet or taken: done; refused, held or a collaborator's: owed
  let n = 0;   // each a newer Save: a rung of the same Save never goes back to `page` (keepRung)
  const page = (o) => put(Object.assign({ id: 'page:' + c.key, kind: 'page', key: c.key, doc: key, pick: 'A', at: now - 50 + (n++) }, o));
  page({ state: 'page', owner: true, hash: 'h1' }); assert.equal(t.stateOf(D, C), 'done');
  page({ state: 'taken', owner: true, hash: 'h1' }); assert.equal(t.stateOf(D, C), 'done');
  page({ state: 'refused', owner: true, hash: 'h1', why: 'a heading in an answer' }); assert.equal(t.stateOf(D, C), 'owed');
  page({ state: 'held', owner: true, hash: 'h1', why: 'refused: held by session 1234' }); assert.equal(t.stateOf(D, C), 'owed');
  page({ state: 'page', owner: false, hash: 'h1' }); assert.equal(t.stateOf(D, C), 'owed', 'a collaborator\'s Save is no owner\'s answer');
  page({ state: 'page', hash: 'h1' }); assert.equal(t.stateOf(D, C), 'owed', 'a note from before the owner verdict');
  page({ state: 'page', owner: true, hash: 'h0' }); assert.equal(t.stateOf(D, C), 'owed', 'a Save on the question before its revision');
  page({ state: 'page', owner: true }); assert.equal(t.stateOf(D, C), 'owed', 'a page rung with no hash');
});
test('a page rung the pass judged stays judged when an older snapshot still says page (the review loop, issue [page-rung-outcome])', () => {
  const key = 'demo@claude/d:docs/d.md', now = Math.round(Date.now() / 1000);
  const c = { key: key + '#D1', item: 'D1', tier: ['yours', ''], options: [['A', 'x'], ['B', 'y']], hash: 'h1' };
  const rung = (st, at, why) => Object.assign({ id: 'page:' + c.key, kind: 'page', key: c.key, doc: key, pick: 'A', state: st, status: st, owner: true, hash: 'h1', at }, why ? { why } : {});
  // the snapshot, read last by receipts(), still holds the Save as `page`; the listener pushed its refusal to the anchor
  const state = { as_of: 10, columns: [{ name: 'Owner', cards: [c] }], queue: { docs: [{ key, title: 'd', items: [c.key], mode: 'ask' }] },
                  receipts: { ['page:' + c.key]: rung('page', now - 5) } };
  let anchor = { ['page:' + c.key]: rung('refused', now - 5, 'a heading in an answer') };
  const store = {}, el = { classList: { add() {}, remove() {} }, textContent: '' }, window = {};
  const rcpt = { getAttribute() { return JSON.stringify(anchor); } };
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { stateOf, receipts }; savebar = function () {}; render = function () {}; refresh = function () {}; openSheet = function () {}; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : id === 'helm-receipt' ? rcpt : null; }, querySelector() { return el; }, querySelectorAll() { return []; }, addEventListener() {} },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const H = window.HELM, t = H.test, C = H.S().columns[0].cards[0], D = H.S().queue.docs[0];
  assert.equal(t.receipts()['page:' + c.key].state, 'refused');
  assert.equal(t.stateOf(D, C), 'owed', 'a refused Save never reads answered again from an older copy');
  anchor = { ['page:' + c.key]: rung('taken', now - 5) }; H.S().receipts = { ['page:' + c.key]: rung('held', now - 5, 'refused: held by session 1') };
  assert.equal(t.receipts()['page:' + c.key].state, 'taken', 'the run host took it in: another host\'s held does not hide it');
  H.S().receipts = { ['page:' + c.key]: rung('page', now - 1) };
  assert.equal(t.receipts()['page:' + c.key].state, 'page', 'a newer Save of the item still wins');
});
test('a failed Save keeps the void an earlier failed write left in page memory (the fix round\'s review)', () => {
  const key = 'demo@claude/test:docs/v.md';
  const mk = (it) => ({ key: key + '#' + it, item: it, tier: 'irreversible', rec: 'A', recommended: 'A', options: [['A', 'x'], ['B', 'y']], hash: 'h1' });
  const state = { columns: [{ name: 'Owner', cards: [mk('D1'), mk('D2')] }], queue: { docs: [{ key, title: 'v', items: [key + '#D1', key + '#D2'], mode: 'ask' }] } };
  const store = {}, el = { classList: { add() {}, remove() {} }, textContent: '' }, window = {};
  let refuse = '';
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { voidRec, doSave }; savebar = function () {}; render = function () {}; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; }, querySelector() { return el; }, addEventListener() {} },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { if (refuse === k) throw Error('full'); store[k] = v; } }
  });
  const H = window.HELM;
  H.draft(key, 'D1', '= recommended'); H.draft(key, 'D2', 'B'); H.test.doSave();
  assert.equal(H.saved()[key].items.D1, '= recommended');
  refuse = 'helm-saved';
  H.S().columns[0].cards[0].hash = 'h2'; H.test.voidRec();   // the void's own write of helm-saved fails: page memory holds it
  assert.equal(H.saved()[key].items.D1, undefined);
  H.draft(key, 'D2', 'A'); H.test.doSave();   // the Save fails too
  assert.equal(H.saved()[key].items.D1, undefined, JSON.stringify(H.saved()));   // never the stored voided R again
  assert.equal(H.unkept, true);
  refuse = ''; H.test.doSave();
  assert.equal(JSON.stringify(JSON.parse(store['helm-saved'])[key].items), '{"D2":"A"}'); assert.equal(H.unkept, false);
});
test('an R stays while a poll could not read its row\'s tier; a doc\'s own pick yields to a mode set since (the landing\'s review, round 1)', () => {
  const key = 'demo@claude/r:docs/r.md';
  const c = { key: key + '#D1', item: 'D1', tier: ['held', 'money'], rec: 'A', recommended: 'A', options: [['A', 'x'], ['B', 'y']], hash: 'h1' };
  const d = { key, title: 'r', items: [c.key], mode: 'auto' };
  const state = { as_of: 10, columns: [{ name: 'Owner', cards: [c] }], queue: { docs: [d] } };
  const store = {}, el = { classList: { add() {}, remove() {} }, textContent: '' }, window = {};
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { voidRec, doSave, docMode, putMode, stateOf }; savebar = function () {}; render = function () {}; refresh = function () {}; openSheet = function () {}; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; }, querySelector() { return el; }, querySelectorAll() { return []; }, addEventListener() {} },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const H = window.HELM, C = H.S().columns[0].cards[0], D = H.S().queue.docs[0];
  H.draft(key, 'D1', '= recommended'); H.test.doSave();
  delete C.tier; delete C.rec; H.S().as_of = 20; H.test.voidRec();
  assert.equal(H.drafts()[key].D1.text, '= recommended'); assert.equal(H.saved()[key].items.D1, '= recommended');
  C.tier = ['held', 'money']; C.rec = 'A'; H.S().as_of = 30; H.test.voidRec();
  assert.equal(H.drafts()[key].D1.text, '= recommended'); assert.equal(H.saved()[key].items.D1, '= recommended');
  // a doc with no ship: yolo picked here stands while its own mode stands, and yields once helm lowers it
  H.draft(key, 'D1', '');
  H.test.putMode(D, 'yolo'); assert.equal(H.test.docMode(D), 'yolo');
  D.mode = 'ask'; assert.equal(H.test.docMode(D), 'ask'); assert.notEqual(H.test.stateOf(D, C), 'taken');
  // a bare string kept before is made over an unknown mode: ignored
  store['helm-modes'] = JSON.stringify({ ['doc:' + key]: 'yolo' }); assert.equal(H.test.docMode(D), 'ask');
  // a ship not on the timeline: the same rule
  Object.assign(D, { ship_id: 'p9', ship: 'nine', mode: 'auto' });
  H.test.putMode(D, 'yolo'); assert.equal(H.test.docMode(D), 'yolo');
  D.mode = 'ask'; assert.equal(H.test.docMode(D), 'ask');
});
test('a listed ship\'s doc shares its pick with the ship\'s page, yet starts from its own mode; a row\'s tier without rec reads the letter (the S12 merge\'s landing review)', () => {
  const key = 'demo@claude/s:docs/s.md';
  const c = { key: key + '#D1', item: 'D1', tier: ['safe', ''], rec: 'A', recommended: 'A', options: [['A', 'x'], ['B', 'y']], hash: 'h1' };
  const d = { key, title: 's', ship: 'ship one', ship_id: 'p1', mode: 'ask', items: [c.key] };
  const state = { columns: [{ name: 'Owner', cards: [c] }], queue: { docs: [d] }, timeline: [{ id: 'p1', plan: 'ship one', mode: 'default', bars: [] }] };
  const store = {}, el = { classList: { add() {}, remove() {} }, textContent: '' }, window = {};
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { docMode, putMode, modeOf, setMode, shipOf, tierOf, stateOf, yoloSheet }; savebar = function () {}; render = function () {}; refresh = function () {}; openSheet = function () {}; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; }, querySelector() { return el; }, querySelectorAll() { return []; }, addEventListener() {} },
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const t = window.HELM.test, D = window.HELM.S().queue.docs[0], C = window.HELM.S().columns[0].cards[0], ship = () => t.modeOf(t.shipOf('p1'));
  // the ship runs auto (helm's default); this doc's task runs ask: nothing takes its safe question
  assert.equal(t.docMode(D), 'ask'); assert.equal(t.stateOf(D, C), 'owed'); assert.equal(ship(), 'auto');
  t.putMode(D, 'dnd');   // Decide's switch is the ship's page's too
  assert.equal(t.docMode(D), 'dnd'); assert.equal(ship(), 'dnd');
  assert.equal(JSON.parse(store['helm-modes']).p1.mode, 'dnd');
  t.setMode('p1', 'yolo'); assert.equal(t.docMode(D), 'yolo');   // and the page's is Decide's
  t.setMode('p1', 'auto'); assert.equal(t.docMode(D), 'ask');     // the ship's own mode back: the doc reads its own again
  window.HELM.S().timeline = [];   // the row rolls off: the pick stays
  t.putMode(D, 'dnd'); assert.equal(t.docMode(D), 'dnd');
  window.HELM.S().timeline = [{ id: 'p1', plan: 'ship one', mode: 'default', bars: [] }];
  store['helm-modes'] = JSON.stringify({ 'ship:p1': 'auto' }); window.HELM.S().timeline = [];
  assert.equal(t.docMode(D), 'auto');   // a pick kept before the merge, by its old key
  // a poll row from before S11 carries keel's tier and no rec: the letter comes from the recommendation
  assert.equal(t.tierOf({ tier: ['safe', ''], recommended: 'A — the fast one', options: [['A', 'x']] }).rec, 'A');
  // round 2: the poll drops keel's '', so a question keel made yours reads no letter from its prose
  assert.equal(t.tierOf({ tier: ['yours', 'conditional'], recommended: 'A if it passes', options: [['A', 'x']] }).rec, '');
  // round 2: a pick made while the ship was not listed keeps standing once it is, judged by the doc's own mode
  store['helm-modes'] = '{}'; window.HELM.S().timeline = [];
  t.putMode(D, 'yolo'); assert.equal(JSON.parse(store['helm-modes']).p1.over, 'doc');
  window.HELM.S().timeline = [{ id: 'p1', plan: 'ship one', mode: 'dnd', bars: [] }];
  assert.equal(t.docMode(D), 'yolo');
  D.mode = 'dnd'; assert.equal(t.docMode(D), 'dnd'); D.mode = 'ask';   // the doc's own mode moved since: the newer word
  // round 2: the ship's yolo confirm names a held pick of its Decide doc whose poll card carries no plan_id
  store['helm-modes'] = '{}'; window.HELM.S().timeline = [{ id: 'p1', plan: 'ship one', mode: 'default', bars: [] }];
  Object.assign(C, { kind: 'ask', tier: ['held', 'money'], recommended: 'A — pay $500', title: 'Buy it?', ref: 'docs/s.md#D1', rel: 'docs/s.md', repo: 'demo' });
  t.yoloSheet(t.shipOf('p1'));
  assert.match(el.innerHTML, /Buy it\?/); assert.doesNotMatch(el.innerHTML, /No held, one-way or unmarked pick is open/);
  // round 2's verifier, item 8: an untiered question of the ship's Decide doc stops the confirm as it stops Decide
  delete C.tier; delete C.rec; delete C.hash; Object.assign(C, { plan_id: 'p1', recommended: 'A — wipe', reversible: 'no', title: 'Wipe it?' });
  assert.equal(t.tierOf(C).cls, 'no tier');
  t.yoloSheet(t.shipOf('p1'));
  assert.match(el.innerHTML, /yolo-stops[^<]*Wipe it\? \(its tier did not read\)/);
});
test('a refused saved mark keeps the earlier mark and the latest answer available to Copy', () => {
  const b = storageBoard(), H = b.H;
  H.draft('doc', 'D1', 'A'); H.test.doSave();
  H.draft('doc', 'D1', 'B'); b.refuse('helm-saved'); H.test.doSave();
  assert.equal(H.saved().doc.items.D1, 'A'); assert.equal(b.copy(), 'doc D1: B');
  b.refuse(''); H.test.doSave(); assert.equal(H.saved().doc.items.D1, 'B');
});
test('a pick held in page memory cannot retain a duplicate doc when it changes groups', () => {
  const b = storageBoard(), H = b.H;
  b.refuse('*'); H.draft('doc', 'D1', 'B');
  const answer = { nodeType: 1, type: 'textarea', tagName: 'TEXTAREA', value: 'B', defaultValue: 'A',
    matches() { return true; }, hasAttribute() { return false; }, getAttribute() { return 'ans'; } };
  const doc = { nodeType: 1, contains() { return false; }, matches() { return false; }, querySelectorAll() { return [answer]; } };
  assert.equal(H.unkept, true); assert.equal(H.test.holds(doc), false);
  assert.equal(b.copy(), 'doc D1: B');
});
test('Engine room and sheets share keys cleanly with Decide: view switches clear econfirm and release keel, typing esc blurs first, sheet holds ⌘⏎', () => {
  let released = 0, saved = 0, escaped = 0, sheetOpen = false, current = null;
  const left = [], listeners = [], pointerListeners = [], clicked = [], focused = [], store = {}, cl = { remove() {}, add() {}, toggle() {} };
  const scrim = { classList: cl, addEventListener() {} }, sheet = { classList: cl };
  const window = {
    KDC: { init(cfg) { this.cfg = cfg; }, click(button) { clicked.push(button); }, takeRec() { return 'ticked'; }, items() { return []; }, sync() {}, applyMode() {}, K: { release() { released++; }, cur() { return current; }, focus(s, k) { focused.push([s, k]); } } },
    ENGINE_ADAPT() { return {}; },
    ENGINE_VIEW(ctx) {
      return {
        head() { return { e: '', h1: '', sub: '' }; }, html() { return ''; }, verb() {},
        leave(all) { left.push(!!all); },   // go() closes the room's sheet and strip as its view leaves (review-1)
        escape() { if (!ctx.V.econfirm) return false; ctx.V.econfirm = null; escaped++; return true; }
      };
    }
  };
  const document = {
    body: { dataset: {}, classList: cl }, documentElement: { dataset: {} }, activeElement: null,
    getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify({ columns: [{ name: 'Owner', cards: [] }], queue: { docs: [] } }) } : null; },
    querySelector(s) { if (s === '#sheet.on, #csheet.on') return sheetOpen ? sheet : null; if (s === '#scrim') return scrim; return sheet; },
    querySelectorAll() { return []; },
    addEventListener(type, fn, cap) { if (type === 'keydown') listeners.push({ fn, cap: !!cap }); else if (type === 'click') pointerListeners.push(fn); }
  };
  const patched = source
    .replace('  function render() {', '  function render() { return; }\n  function _origRender() {')
    .replace("  addEventListener('resize', function () {", "  B.test = { V }; savebar = function () {}; return; addEventListener('resize', function () {");
  vm.runInNewContext(patched, {
    window, document, innerWidth: 1440, URLSearchParams, location: { search: '' }, history: { replaceState() {} }, scrollTo() {}, Date, setTimeout() {}, clearTimeout() {},
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  listeners.push({ fn(e) { if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') saved++; }, cap: false });
  function fire(key, opts = {}) {
    let stopped = false, prevented = false;
    const e = { key, metaKey: !!opts.metaKey, ctrlKey: !!opts.ctrlKey, altKey: false, shiftKey: false,
      target: opts.target || { closest() { return null; }, blur() {} },
      preventDefault() { prevented = true; }, stopImmediatePropagation() { stopped = true; } };
    for (const l of listeners) { if (!stopped) l.fn(e); }
    return { stopped, prevented };
  }
  const H = window.HELM, V = H.test.V;
  fire('g'); fire('e');
  assert.equal(V.view, 'engine'); assert.equal(released, 1); assert.deepEqual(left, []);
  V.econfirm = { key: 'pin|host-a|q1' };
  let blurred = 0;
  const input = { closest(sel) { return sel.includes('input') ? input : null; }, blur() { blurred++; } };
  fire('Escape', { target: input });
  assert.equal(blurred, 1); assert.ok(V.econfirm); assert.equal(escaped, 0);
  const rEsc = fire('Escape');
  assert.equal(escaped, 1); assert.equal(V.econfirm, null); assert.equal(rEsc.stopped, true);
  V.econfirm = { key: 'pin|host-a|q1' };
  fire('g'); fire('d');
  assert.equal(V.view, 'decide'); assert.equal(V.econfirm, null); assert.equal(released, 2); assert.deepEqual(left, [true]);
  sheetOpen = true;
  const rCmd = fire('Enter', { metaKey: true, target: input });
  assert.equal(rCmd.stopped, true); assert.equal(saved, 0);
  sheetOpen = false;
  current = { dataset: { doc: 'doc', n: 'D1' } };
  const feedback = { closest(sel) { return sel.includes('textarea') ? feedback : null; } };
  fire('x', { target: feedback });
  H.draft('doc', 'D1', 'B'); H.draft('doc', 'feedback', 'x');
  assert.equal(H.drafts().doc.D1.keys, 0);
  assert.equal(H.drafts().doc.feedback.keys, 0);
  fire('x', { target: input }); H.draft('doc', 'D1', 'C');
  assert.equal(H.drafts().doc.D1.keys, 1);   // decision typing still counts
  for (const attr of ['letter', 'none']) {
    const button = { dataset: { [attr]: attr === 'letter' ? 'A' : '1' }, closest() { return current; } };
    const target = { closest(sel) { return sel.includes('.dq button.opt[data-' + attr + ']') ? button : null; } };
    pointerListeners.forEach(fn => fn({ target }));
    assert.equal(clicked[clicked.length - 1], button);
  }
  assert.equal(clicked.length, 2);
  for (const [recVal, wantFocus] of [['A + C', 'A'], ['none', 'none']]) {
    const sec = { dataset: { pick: 'any', rec: recVal } };
    const btn = { dataset: { act: 'rec' }, closest(sel) { return sel === '.dq[data-item]' ? sec : null; } };
    pointerListeners.forEach(fn => fn({ target: { closest(sel) { return sel.includes('[data-act]') ? btn : null; } } }));
    assert.equal(focused[focused.length - 1][1], wantFocus);
  }
  console.log('  ok   the board forwards letter and None row clicks to keel once and focuses Take on sets/none');
});
test('S4: Save emits action envelopes keeping UUID on retry, tracks keys/took_ms/corrections, renders the receipt ladder, and clears both helm-drafts and helm-saved when drained (including S3 review case)', () => {
  const key = 'demo@claude/s4:docs/s4.md';
  const c1 = { key: key + '#D1', item: 'D1', tier: 'safe', rec: 'A', recommended: 'A', options: [['A', 'x'], ['B', 'y']], hash: 'h1' };
  const c2 = { key: key + '#D2', item: 'D2', tier: 'safe', rec: 'B', recommended: 'B', options: [['A', 'x'], ['B', 'y']], hash: 'h2' };
  const state = { columns: [{ name: 'Owner', cards: [c1, c2] }], queue: { docs: [{ key, title: 's4', items: [c1.key, c2.key], mode: 'ask' }] } };
  const store = {}, emitted = [], el = { classList: { add() {}, remove() {} }, textContent: '' };
  let liveListener = null, rcptAttr = '';
  const window = { ss: { emit(name, env) { emitted.push([name, env]); } } };
  const document = {
    getElementById(id) {
      if (id === 'snapshot') return { textContent: JSON.stringify(state) };
      if (id === 'helm-receipt') return { getAttribute(a) { return a === 'data-receipt' ? rcptAttr : ''; } };
      return null;
    },
    querySelector() { return el; },
    querySelectorAll() { return []; },
    addEventListener(type, fn) { if (type === 'ss:live') liveListener = fn; }
  };
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { doSave, unsaved, touchMetric, apply, saveRows }; savebar = function () {}; render = function () {}; return; /* ── the keys sheet'), {
    window, document, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const H = window.HELM;
  H.test.touchMetric(key, 'D1', true); H.test.touchMetric(key, 'D1', true);
  H.draft(key, 'D1', 'A');
  const id1 = H.drafts()[key].D1.id;
  assert.match(id1, /^[0-9a-f-]{36}$/);
  H.draft(key, 'D1', 'B');   // correction
  assert.equal(H.drafts()[key].D1.corrections, 1);
  assert.equal(H.drafts()[key].D1.keys, 2);
  const idB = H.drafts()[key].D1.id;
  H.draft(key, 'D1', 'B');   // same text preserves UUID
  assert.equal(H.drafts()[key].D1.id, idB);
  H.test.doSave();
  assert.equal(emitted.length, 1);
  assert.equal(emitted[0][0], 'helm-action');
  assert.equal(emitted[0][1].id, idB);
  assert.equal(emitted[0][1].kind, 'answer');
  assert.equal(emitted[0][1].key, key + '#D1');
  assert.equal(emitted[0][1].hash, 'h1');
  assert.equal(emitted[0][1].text, 'B');
  assert.equal(emitted[0][1].keys, 2);
  assert.equal(emitted[0][1].corrections, 1);
  assert.equal(H.docReceipt(key).state, 'sent');
  // Retry when saving the doc with a second item: D1 keeps its idB
  H.draft(key, 'D2', '= recommended');
  H.test.doSave();
  assert.equal(emitted.length, 3);
  assert.equal(emitted[1][1].id, idB);
  assert.equal(emitted[2][1].kind, 'take');
  // Receipt ladder states and 10-min not drained threshold: every rung of this doc's Save sent 610 s ago
  const old = Math.round(Date.now() / 1000) - 610, stale = {};
  Object.keys(H.receipts()).forEach((k) => { stale[k] = Object.assign({}, H.receipts()[k], { at: old }); });
  H.takeReceipts(stale);
  assert.equal(H.docReceipt(key).state, 'not drained');
  assert.match(H.docReceipt(key).label, /^not drained — open the board locally \(helm board --open\) or run helm act --drain$/);
  // one drain, D1 pushed and D2 refused: the doc line shows the refusal, D1 leaves the drafts, D2 stays with a new id, unsaved
  const now = Math.round(Date.now() / 1000), ids = { D1: H.drafts()[key].D1.id, D2: H.drafts()[key].D2.id };
  H.takeReceipts({ [ids.D1]: { id: ids.D1, doc: key, key: key + '#D1', state: 'pushed', sha: 'abcdef123456', at: now },
    [ids.D2]: { id: ids.D2, doc: key, key: key + '#D2', state: 'refused', why: 'changed — look again', at: now },
    [key]: { doc: key, state: 'pushed', sha: 'abcdef123456', at: now } });
  assert.equal(H.docReceipt(key).label, 'refused — changed — look again');
  assert.equal(H.drafts()[key].D1, undefined);
  assert.equal(H.drafts()[key].D2.text, '= recommended');
  assert.notEqual(H.drafts()[key].D2.id, ids.D2);
  assert.equal(JSON.stringify(H.test.unsaved(H.drafts(), H.saved())), JSON.stringify({ [key]: ['D2'] }));
  // a doc receipt alone (another Save's, or an older one) clears nothing: a new answer on the doc stays
  H.draft(key, 'D1', 'A');
  H.takeReceipts({ [key]: { doc: key, state: 'pushed', at: now + 1 } });
  assert.equal(H.drafts()[key].D1.text, 'A');
  // the Save of both sends one envelope each, the hash each answer was drafted on; draining both via ss:live clears both stores
  H.test.doSave();
  const sent = emitted.slice(-2).map((e) => e[1]);
  assert.deepEqual(sent.map((e) => e.key).sort(), [key + '#D1', key + '#D2']);
  assert.deepEqual(sent.map((e) => e.hash).sort(), ['h1', 'h2']);
  rcptAttr = JSON.stringify(Object.fromEntries(sent.map((e) => [e.id, { id: e.id, doc: key, key: e.key, state: 'pushed', sha: 'abcdef123456', at: now + 2 }])));
  liveListener();
  assert.equal(H.docReceipt(key).label, "pushed to the doc's branch · abcdef1");
  assert.equal(H.drafts()[key], undefined);
  assert.equal(H.saved()[key], undefined);
  assert.equal(JSON.stringify(H.test.unsaved(H.drafts(), H.saved())), '{}');
  // idea-start S23: a room's answer on the backlog has no hash on its receipt; its row says why and promises no drop
  const saves = (more) => { H.takeReceipts({ 'room-1': Object.assign({ id: 'room-1', kind: 'answer', doc: key, key: key + '#D1', state: 'pushed', sha: 'abcdef123456', at: now + 1 }, more) });
    return H.test.saveRows().filter((r) => /abcdef1/.test(r.label) && r.item === 'D1').map((r) => r.label); };
  assert.deepEqual(Array.from(saves({ why: 'a yes needs a signed answer' })), ["pushed to the doc's branch · abcdef1 — a yes needs a signed answer"]);
  assert.deepEqual(Array.from(saves({ hash: 'h1' })), ["pushed to the doc's branch · abcdef1 · the board drops it at its next pass"]);
  // the D6 round's review, round 2: another host's set through the same anchor never takes back a pushed rung
  rcptAttr = JSON.stringify(Object.fromEntries(sent.map((e) => [e.id, { id: e.id, doc: key, key: e.key, state: 'not pushed', sha: 'bbbbbbb12345', why: 'rejected', at: now + 2 }])));
  liveListener();
  assert.equal(H.docReceipt(key).label, "pushed to the doc's branch · abcdef1");
  rcptAttr = '';
  // round 2's review: an answer drafted after a Save stays unsaved when the Save's receipt comes back
  H.draft(key, 'D1', 'A'); H.test.doSave();
  const d1 = emitted[emitted.length - 1][1];
  H.draft(key, 'D2', 'B');
  H.takeReceipts({ [d1.id]: { id: d1.id, doc: key, key: key + '#D1', state: 'pushed', at: now + 3 } });
  assert.equal(JSON.stringify(H.test.unsaved(H.drafts(), H.saved())), JSON.stringify({ [key]: ['D2'] }));
  // …and a "changed — look again" refusal takes the item's hash as the page now draws it, so the next Save is not refused again
  const moved = JSON.parse(JSON.stringify(state)); moved.columns[0].cards[1].hash = 'h2new'; H.test.apply(moved);
  H.test.doSave();
  const d2 = emitted[emitted.length - 1][1];
  assert.equal(d2.hash, 'h2');
  H.takeReceipts({ [d2.id]: { id: d2.id, doc: key, key: key + '#D2', state: 'refused', why: 'changed — look again', at: now + 4 } });
  assert.equal(H.drafts()[key].D2.hash, 'h2new');
  assert.notEqual(H.drafts()[key].D2.id, d2.id);
  // Feedback uses the same durable draft/receipt lifecycle, with a doc key and no decision hash.
  H.draft(key, 'D2', '');
  H.draft(key, 'feedback', '= recommended');
  const feedbackId = H.drafts()[key].feedback.id, emitFeedback = window.ss.emit;
  window.ss.emit = function () { throw new Error('reply lost after send'); };
  H.test.doSave(key);
  assert.equal(H.drafts()[key].feedback.id, feedbackId);   // retry dedupes even if the first send committed
  assert.equal(H.saved()[key], undefined);
  window.ss.emit = emitFeedback;
  H.test.doSave(key);
  const fb = emitted[emitted.length - 1][1];
  assert.equal(fb.kind, 'feedback'); assert.equal(fb.key, key); assert.equal(fb.hash, '');
  assert.equal(fb.text, '= recommended');
  assert.equal(fb.id, feedbackId);
  H.takeReceipts({ [fb.id]: { id: fb.id, doc: key, key, state: 'refused', why: 'viewer is not the owner', at: now + 5 } });
  assert.equal(H.drafts()[key].feedback.text, '= recommended');
  H.test.doSave(key);
  const retry = emitted[emitted.length - 1][1];
  assert.notEqual(retry.id, fb.id);
  H.takeReceipts({ [retry.id]: { id: retry.id, doc: key, key, state: 'retry', at: now + 6 } });
  assert.equal(H.drafts()[key].feedback.id, retry.id);
  H.draft(key, 'feedback', 'More feedback while the Save drains');
  assert.equal(H.drafts()[key].feedback.corrections, 0);   // feedback is no corrected decision
  H.takeReceipts({ [retry.id]: { id: retry.id, doc: key, key, state: 'pushed', at: now + 7 } });
  assert.equal(H.drafts()[key].feedback.text, 'More feedback while the Save drains');
  H.test.doSave(key);
  const last = emitted[emitted.length - 1][1];
  H.takeReceipts({ [last.id]: { id: last.id, doc: key, key, state: 'pushed', at: now + 8 } });
  assert.equal(H.drafts()[key], undefined); assert.equal(H.saved()[key], undefined);
  // Two Saves before either receipt: the second sends only the extension, and resends the first id.
  H.draft(key, 'feedback', 'Original sentence.'); H.test.doSave(key);
  const original = emitted[emitted.length - 1][1];
  H.draft(key, 'feedback', 'Original sentence. Additional sentence.'); H.test.doSave(key);
  const extension = emitted[emitted.length - 1][1];
  assert.equal(emitted[emitted.length - 2][1].id, original.id);
  assert.equal(extension.text.trim(), 'Additional sentence.');
  assert.notEqual(extension.id, original.id);
  H.takeReceipts({ [extension.id]: { id: extension.id, doc: key, key, state: 'pushed', at: now + 10 } });
  assert.equal(H.drafts()[key].feedback.text, 'Original sentence. Additional sentence.');
  H.takeReceipts({ [original.id]: { id: original.id, doc: key, key, state: 'pushed', at: now + 11 } });
  assert.equal(H.drafts()[key], undefined);
  // An acknowledgement arriving while the extension is unsaved must preserve just the new words.
  H.draft(key, 'feedback', 'Original sentence.'); H.test.doSave(key);
  const first = emitted[emitted.length - 1][1];
  H.draft(key, 'feedback', 'Original sentence. More words.');
  H.takeReceipts({ [first.id]: { id: first.id, doc: key, key, state: 'pushed', at: now + 12 } });
  assert.equal(H.drafts()[key].feedback.text.trim(), 'More words.');
  H.test.doSave(key);
  assert.equal(emitted[emitted.length - 1][1].text.trim(), 'More words.');
  const more = emitted[emitted.length - 1][1];
  H.takeReceipts({ [more.id]: { id: more.id, doc: key, key, state: 'pushed', at: now + 13 } });
  H.draft(key, 'feedback', 'Keep the submitted event'); H.test.doSave(key);
  const cleared = emitted[emitted.length - 1][1];
  H.draft(key, 'feedback', null); H.test.doSave(key);
  assert.equal(emitted[emitted.length - 1][1].id, cleared.id);
  assert.equal(emitted[emitted.length - 1][1].text, 'Keep the submitted event');
  H.takeReceipts({ [cleared.id]: { id: cleared.id, doc: key, key, state: 'pending', at: now + 14 } });
  assert.equal(H.drafts()[key], undefined);
  // D1-A (the landing's fix round): a feedback row refused for good leaves the outbox and its words leave the box, as a
  // refused answer's draft does, and the toast quotes them; no later Save resends it (kept, every Save resent it)
  const goneWhy = 'the branch is gone from origin (landed or closed): answer where the doc is now';
  H.draft(key, 'D1', 'A'); H.draft(key, 'feedback', 'Words the drainer\ncannot take'); H.test.doSave(key);
  const both = emitted.slice(-2).map((e) => e[1]), fbGone = both.filter((e) => e.kind === 'feedback')[0], d1Gone = both.filter((e) => e.kind === 'answer')[0];
  H.takeReceipts({ [fbGone.id]: { id: fbGone.id, doc: key, key, state: 'refused', why: goneWhy, at: now + 15 },
    [d1Gone.id]: { id: d1Gone.id, doc: key, key: key + '#D1', state: 'refused', why: goneWhy, at: now + 15 } });
  assert.equal(H.drafts()[key], undefined, JSON.stringify(H.drafts()));
  assert.equal(H.saved()[key], undefined);
  assert.equal(JSON.stringify(H.test.unsaved(H.drafts(), H.saved())), '{}');
  assert.equal(el.textContent, 'Feedback not taken — "Words the drainer cannot take": ' + goneWhy + '; and 1 answer — D1: ' + goneWhy + ': cleared');
  let n0 = emitted.length; H.test.doSave(key);
  assert.equal(emitted.length, n0, 'never resent');
  // words typed since the Save stay, unsaved, and the next Save sends them alone under a new id
  H.draft(key, 'feedback', 'Sent words.'); H.test.doSave(key);
  const sentRow = emitted[emitted.length - 1][1];
  H.draft(key, 'feedback', 'Sent words. Typed since.');
  H.takeReceipts({ [sentRow.id]: { id: sentRow.id, doc: key, key, state: 'refused', why: 'guarded: answer where the doc is', at: now + 16 } });
  assert.equal(H.drafts()[key].feedback.text.trim(), 'Typed since.');
  assert.equal(H.drafts()[key].feedback.outbox.length, 0);
  assert.equal(el.textContent, 'Your feedback was not taken — "Sent words.": guarded: answer where the doc is: cleared');
  assert.equal(JSON.stringify(H.test.unsaved(H.drafts(), H.saved())), JSON.stringify({ [key]: ['feedback'] }));
  H.test.doSave(key);
  const since = emitted[emitted.length - 1][1];
  assert.equal(since.text.trim(), 'Typed since.'); assert.notEqual(since.id, sentRow.id);
  H.takeReceipts({ [since.id]: { id: since.id, doc: key, key, state: 'pushed', at: now + 17 } });
  assert.equal(H.drafts()[key], undefined);
  // two Saves, the first refused for good while the second waits: only the second is sent again, and once it is taken
  // the box clears of both
  H.draft(key, 'feedback', 'One.'); H.test.doSave(key);
  const one = emitted[emitted.length - 1][1];
  H.draft(key, 'feedback', 'One. Two.'); H.test.doSave(key);
  const two = emitted[emitted.length - 1][1];
  H.takeReceipts({ [one.id]: { id: one.id, doc: key, key, state: 'refused', why: 'invalid key: must be repo@claude/branch:rel', at: now + 18 } });
  assert.equal(JSON.stringify(H.drafts()[key].feedback.outbox.map((r) => r.id)), JSON.stringify([two.id]));
  H.draft(key, 'feedback', 'One. Two. Three.'); n0 = emitted.length; H.test.doSave(key);
  const again = emitted.slice(n0).map((e) => e[1]);
  assert.ok(!again.some((e) => e.id === one.id), 'the refused row is never resent');
  assert.ok(again.some((e) => e.id === two.id));
  assert.equal(again.filter((e) => e.id !== two.id)[0].text.trim(), 'Three.');
  H.takeReceipts(Object.fromEntries(again.map((e) => [e.id, { id: e.id, doc: key, key, state: 'pushed', at: now + 19 }])));
  assert.equal(H.drafts()[key], undefined, JSON.stringify(H.drafts()));
});
test('S4 fix round (D5-A): a refused R on a moved card drops in that apply, an id-less saved answer reads unsaved, a superseded answer leaves, G6 counts no typed capital', () => {
  const key = 'demo@claude/s4:docs/s4.md';
  const c1 = { key: key + '#D1', item: 'D1', tier: 'safe', rec: 'A', recommended: 'A', options: [['A', 'x'], ['B', 'y']], hash: 'h1' };
  const c2 = { key: key + '#D2', item: 'D2', tier: 'safe', rec: 'B', recommended: 'B', options: [['A', 'x'], ['B', 'y']], hash: 'h2' };
  const state = { as_of: 10, columns: [{ name: 'Owner', cards: [c1, c2] }], queue: { docs: [{ key, title: 's4', items: [c1.key, c2.key], mode: 'ask' }] } };
  const store = {}, emitted = [], el = { classList: { add() {}, remove() {} }, textContent: '' };
  const window = { ss: { emit(name, env) { emitted.push([name, env]); } } };
  const document = {
    getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; },
    querySelector() { return el; }, querySelectorAll() { return []; }, addEventListener() {}
  };
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  B.test = { doSave, unsaved, voidRec, apply }; savebar = function () {}; render = function () {}; return; /* ── the keys sheet'), {
    window, document, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    localStorage: { getItem(k) { return store[k]; }, setItem(k, v) { store[k] = v; } }
  });
  const H = window.HELM, open = () => JSON.stringify(H.test.unsaved(H.drafts(), H.saved()));
  const now = Math.round(Date.now() / 1000);
  // item 1: an R, Saved; its refusal ("changed") and the moved card come in one poll; apply then render's voidRec drop it
  H.draft(key, 'D2', '= recommended'); H.test.doSave();
  const r = emitted[emitted.length - 1][1];
  const moved = JSON.parse(JSON.stringify(state)); moved.as_of = 20; moved.columns[0].cards[1].hash = 'h2new';
  moved.receipts = { [r.id]: { id: r.id, doc: key, key: key + '#D2', state: 'refused', why: 'changed — look again', at: now } };
  H.test.apply(moved); H.test.voidRec();
  assert.equal((H.drafts()[key] || {}).D2, undefined, JSON.stringify(H.drafts()));
  assert.equal(open(), '{}');
  // a letter refused the same way still takes the new hash (round 2's review)
  H.draft(key, 'D1', 'B'); H.test.doSave();
  const l = emitted[emitted.length - 1][1];
  const moved2 = JSON.parse(JSON.stringify(moved)); moved2.as_of = 30; moved2.columns[0].cards[0].hash = 'h1new';
  moved2.receipts = { [l.id]: { id: l.id, doc: key, key: key + '#D1', state: 'refused', why: 'changed — look again', at: now + 1 } };
  H.test.apply(moved2); H.test.voidRec();
  assert.equal(H.drafts()[key].D1.text, 'B'); assert.equal(H.drafts()[key].D1.hash, 'h1new');
  // item 3: an answer saved before S4 (S11's Save: no envelope id) reads unsaved, and the Save sends it with a fresh id
  const d = { [key]: { D1: { text: 'A', at: Date.now() - 5000 } } };
  store['helm-drafts'] = JSON.stringify(d);
  store['helm-saved'] = JSON.stringify({ [key]: { at: Date.now() - 4000, sig: JSON.stringify([['D1', 'A']]), items: { D1: 'A' } } });
  assert.equal(open(), JSON.stringify({ [key]: ['D1'] }));
  const n = emitted.length; H.test.doSave();
  assert.equal(emitted.length, n + 1); assert.match(emitted[n][1].id, /^[0-9a-f-]{36}$/); assert.equal(emitted[n][1].text, 'A');
  assert.equal(H.drafts()[key].D1.id, emitted[n][1].id); assert.equal(open(), '{}');
  // review item 9: it had no hash either (S11 stamped an R's alone), so it goes with none, and the drainer's "no item hash"
  // refusal re-stamps it from the card: the owner's next Save sends the hash of the item they now see
  assert.equal(emitted[n][1].hash, '');
  H.takeReceipts({ [emitted[n][1].id]: { id: emitted[n][1].id, doc: key, key: key + '#D1', state: 'refused', why: 'no item hash: open the doc and save again', at: now + 2 } });
  assert.equal(H.drafts()[key].D1.hash, 'h1new'); assert.equal(open(), JSON.stringify({ [key]: ['D1'] }));
  // an older mark without a sig: the id-less answer reads unsaved too
  store['helm-drafts'] = JSON.stringify(d); store['helm-saved'] = JSON.stringify({ [key]: Date.now() - 1000 });
  assert.equal(open(), JSON.stringify({ [key]: ['D1'] }));
  // a superseded answer leaves the drafts (a newer answer to its item was taken) and never wins the doc line's tie
  H.draft(key, 'D1', 'B'); H.test.doSave();
  const s = emitted[emitted.length - 1][1];
  H.takeReceipts({ [s.id]: { id: s.id, doc: key, key: key + '#D1', state: 'refused', why: 'superseded by a newer answer to D1', at: now + 5 },
    [key]: { doc: key, key: key + '#D1', state: 'pushed', sha: 'abcdef123456', at: now + 5 } });
  assert.equal((H.drafts()[key] || {}).D1, undefined, JSON.stringify(H.drafts()));
  assert.equal(H.docReceipt(key).label, "pushed to the doc's branch · abcdef1");
  // G6: words typed from a capital extend the first key; a pick changed is one correction
  H.draft(key, 'D9', 'T'); H.draft(key, 'D9', 'Th'); H.draft(key, 'D9', 'This one');
  assert.equal(H.drafts()[key].D9.corrections || 0, 0);
  H.draft(key, 'D8', 'A'); H.draft(key, 'D8', 'B');
  assert.equal(H.drafts()[key].D8.corrections, 1);
  // review item 6: a refusal no Save can pass (answered already) clears its draft and says so; a "changed" one stays
  H.draft(key, 'D2', 'A'); H.test.doSave();
  const fin = emitted[emitted.length - 1][1];
  H.takeReceipts({ [fin.id]: { id: fin.id, doc: key, key: key + '#D2', state: 'refused', why: 'answered already by a skipper', at: now + 6 } });
  assert.equal((H.drafts()[key] || {}).D2, undefined, JSON.stringify(H.drafts()));
  assert.match(el.textContent, /^Your answer was not taken — D2: answered already by a skipper: cleared$/);
  // the landing review's S3: a held worktree that lacks the doc yet is no final refusal, the draft stays; a missing item is
  H.draft(key, 'D4', 'A'); H.test.doSave();
  const nd = emitted[emitted.length - 1][1];
  H.takeReceipts({ [nd.id]: { id: nd.id, doc: key, key: key + '#D4', state: 'refused', why: 'docs/x.md is not in /wt/held', at: now + 6.5 } });
  assert.equal(H.drafts()[key].D4.text, 'A');
  const nd2 = H.drafts()[key].D4.id;
  H.takeReceipts({ [nd2]: { id: nd2, doc: key, key: key + '#D4', state: 'refused', why: 'D4 is not in docs/x.md', at: now + 6.6 } });
  assert.equal((H.drafts()[key] || {}).D4, undefined, JSON.stringify(H.drafts()));
  // round 2's review: another host's refusal of an id one host pushed never takes the pushed rung back
  H.takeReceipts({ 'p-one': { id: 'p-one', doc: key, key: key + '#D4', state: 'pushed', sha: 'aaaaaaa', at: now + 6.7 } });
  H.takeReceipts({ 'p-one': { id: 'p-one', doc: key, key: key + '#D4', state: 'refused', why: 'diverged: answer where the doc is', at: now + 6.8 } });
  assert.equal(H.receipts()['p-one'].state, 'pushed');
  // round 2's review, item 1: a viewer's refusal keeps the draft (a config line or the local road passes it), with a new id
  H.draft(key, 'D7', 'B — after the window'); H.test.doSave();
  const vw = emitted[emitted.length - 1][1];
  H.takeReceipts({ [vw.id]: { id: vw.id, doc: key, key: key + '#D7', state: 'refused', why: "viewer 'Alex' is not Sam", at: now + 7 } });
  assert.equal(H.drafts()[key].D7.text, 'B — after the window'); assert.notEqual(H.drafts()[key].D7.id, vw.id);
  // item 6: a second host's "answered already" for a superseded id never beats the pushed rung beside it
  H.takeReceipts({ 'x-old': { id: 'x-old', doc: key, key: key + '#D7', state: 'refused', why: 'answered already by Sam', at: now + 8 },
    'x-new': { id: 'x-new', doc: key, key: key + '#D7', state: 'pushed', sha: 'fedcba987654', at: now + 8 } });
  assert.equal(H.docReceipt(key).label, "pushed to the doc's branch · fedcba9");
  // D6's item 3: one drain that pushed D7 and found D5 answered already shows the refusal: no rung beside it took D5
  H.takeReceipts({ 'y-took': { id: 'y-took', doc: key, key: key + '#D7', state: 'pushed', sha: '0123456789ab', at: now + 9 },
    'y-lost': { id: 'y-lost', doc: key, key: key + '#D5', state: 'refused', why: 'answered already by a skipper', at: now + 9 } });
  assert.equal(H.docReceipt(key).label, 'refused — answered already by a skipper');
  // the D6 round's review: an older answer pushed beside the owner's newer one refused "answered already" for the same
  // item shows the refusal (env_at, each envelope's own time); an older one refused beside a newer pushed stays hidden
  H.takeReceipts({ 'z-old': { id: 'z-old', doc: key, key: key + '#D6', state: 'pushed', sha: '1111111aaaaa', at: now + 9.5, env_at: 100 },
    'z-new': { id: 'z-new', doc: key, key: key + '#D6', state: 'refused', why: 'answered already by a skipper', at: now + 9.5, env_at: 200 } });
  assert.equal(H.docReceipt(key).label, 'refused — answered already by a skipper');
  H.takeReceipts({ 'w-old': { id: 'w-old', doc: key, key: key + '#D6', state: 'refused', why: 'answered already by Sam', at: now + 9.6, env_at: 100 },
    'w-new': { id: 'w-new', doc: key, key: key + '#D6', state: 'pushed', sha: '2222222bbbbb', at: now + 9.6, env_at: 200 } });
  assert.equal(H.docReceipt(key).label, "pushed to the doc's branch · 2222222");
  // the D6 round's review: one id's pushed rung is never taken back by another host's not pushed for it
  H.takeReceipts({ 'w-new': { id: 'w-new', doc: key, key: key + '#D6', state: 'not pushed', sha: '3333333ccccc', why: 'rejected', at: now + 9.7 } });
  assert.equal(JSON.parse(store['helm-receipts'])['w-new'].state, 'pushed');
  // the D6 round's review, round 2: a push that failed is tried again next pass: its draft and id stay, the line says so
  H.draft(key, 'D3', 'B'); H.test.doSave();
  const rt = emitted[emitted.length - 1][1];
  H.takeReceipts({ [rt.id]: { id: rt.id, doc: key, key: key + '#D3', state: 'retry', why: 'could not resolve host', at: now + 9.8 } });
  assert.equal(H.drafts()[key].D3.id, rt.id);
  assert.equal(H.docReceipt(key).label, 'not pushed yet — could not resolve host — tried again next pass');
  // D6's item 2: a malformed key's refusal is final: its draft leaves (a kept one was resent on every Save), and says so
  H.draft(key, 'D4', 'A'); H.test.doSave();
  const bad = emitted[emitted.length - 1][1];
  H.takeReceipts({ [bad.id]: { id: bad.id, doc: key, key: key + '#D4', state: 'refused', why: 'invalid key: must be repo@claude/branch:rel#Dn', at: now + 10 } });
  assert.equal((H.drafts()[key] || {}).D4, undefined, JSON.stringify(H.drafts()));
  assert.match(el.textContent, /^Your answer was not taken — D4: invalid key: must be repo@claude\/branch:rel#Dn: cleared$/);
  const sent = emitted.length; H.test.doSave();
  assert.ok(!emitted.slice(sent).some(function (e) { return e[1] && e[1].id === bad.id; }), 'never resent');
  // review item 4: a rung older than seven days leaves helm-receipts, bar one a held draft's id names
  const old = now - 8 * 86400, keepId = H.drafts()[key].D8.id;
  H.takeReceipts({ 'gone-1': { id: 'gone-1', doc: key, state: 'pushed', at: old }, [keepId]: { id: keepId, doc: key, state: 'sent', at: old } });
  const kept = JSON.parse(store['helm-receipts']);
  assert.equal(kept['gone-1'], undefined); assert.ok(kept[keepId]); assert.ok(kept[fin.id]);
});
test('S4 fix round (review item 8): an action carries the card\'s session id beside its run name', () => {
  const card = { key: 'stall:run-x', kind: 'stall', run: 'run-x', session: '0f3c2a1e-1111-4222-8333-444455556666', title: 'stuck', hash: 'hs' };
  const state = { columns: [{ name: 'Owner', cards: [card] }], queue: { docs: [] } };
  const emitted = [], window = { ss: { emit(name, env) { emitted.push(env); } } };
  vm.runInNewContext(source.replace('  /* ── the keys sheet', '  savebar = function () {}; render = function () {}; return; /* ── the keys sheet'), {
    window, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {},
    document: { getElementById(id) { return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null; }, querySelector() { return { classList: { add() {}, remove() {} } }; }, querySelectorAll() { return []; }, addEventListener() {} },
    localStorage: { getItem() { return null; }, setItem() {} }
  });
  window.HELM.act('hail', 'stall:run-x');
  assert.equal(emitted[0].run, 'run-x'); assert.equal(emitted[0].session, card.session);
});
test('backlog-flow S6: dayBacklog renders per-repo bound and filer lines, escapes markup, and shows unread as unread', () => {
  const fnMatch = source.match(/function dayBacklog\(R\)\s*\{[\s\S]*?\n  \}/);
  assert(fnMatch, 'dayBacklog missing from board.js');
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ctx = { esc };
  vm.runInNewContext(fnMatch[0] + '\nthis.dayBacklog = dayBacklog;', ctx);
  const ok = ctx.dayBacklog({
    backlog: {
      state: 'ok', why: '', hidden: 1,
      repos: [{
        line: 'demo: 90 takeable live, bound 40 · 14 days: 99 filed, 33 fixed, 0 forgotten · latent 600 · held 165 · <b>x</b>',
        filer: { line: 'filer (14 days): not_here 3 (host 1, landed 2, brief 0) · own-diff B 4 · comment-left 1 · unfixed refusals 1 of 2' }
      }]
    }
  });
  assert(ok.includes('demo: 90 takeable live, bound 40') && ok.includes('&lt;b&gt;x&lt;/b&gt;') && !ok.includes('<b>x</b>'));
  assert(ok.includes('not_here 3 (host 1, landed 2, brief 0)') && ok.includes('1 repo counted, never named'));
  const unr = ctx.dayBacklog({ backlog: { state: 'unread', why: 'no bound pass finished', repos: [] } });
  assert(unr.includes('Backlog: unread — no bound pass finished.') && !unr.includes('counted, never named'));
  const unrHid = ctx.dayBacklog({ backlog: { state: 'unread', why: 'no bound pass finished', hidden: 2, repos: [] } });
  assert(unrHid.includes('Backlog: unread — no bound pass finished. 2 repos counted, never named.'));
  const unrHid1 = ctx.dayBacklog({ backlog: { state: 'unread', why: '', hidden: 1, repos: [] } });
  assert(unrHid1.includes('Backlog: unread. 1 repo counted, never named.'));
  assert.equal(ctx.dayBacklog({}), '');
});
process.exitCode = failed ? 1 : 0;
JS

cat > "$T/ship_ids.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import helm_render as h
own = h.board_columns()[0]
cards = [dict(column=own, kind="ask", repo="demo", branch="claude/test", rel="docs/%s.md" % ship,
              key="demo@claude/test:docs/%s.md#D1" % ship, item="D1", plan="Board refresh", plan_id=ship)
         for ship in ("alpha", "beta")]
docs = h.decide_queue(cards)[0]["docs"]
print(sorted((d["ship_id"], d["ship"]) for d in docs) == [("alpha", "Board refresh"), ("beta", "Board refresh")])
PY
check "$(python3 "$T/ship_ids.py" "$B" 2>&1)" "True" "the poll carries each ship ID separately from its display title"

echo "board_page: one pass over board.html, keel's foundation inlined (S3)"
cat > "$T/page.py" <<'PY'
import json, re, sys, html
sys.path.insert(0, sys.argv[1])
import helm_render as h
st = json.load(open(sys.argv[2]))
p = h.board_page(st, "Helm · board")
snap = re.findall(r'<script type="application/json" id="snapshot">(.*?)</script>', p, re.S)
back = json.loads(snap[0]) if len(snap) == 1 else None
print(re.findall(r"\{\{[A-Z_]+\}\}", p.replace("{{STATE}} in a title", "")) == [],
      '<meta name="ss-streams" content="plans/*">' in p, "window.ART" in p and "window.FX" in p or "FX = window.FX" in p,
      len(snap), back == st, "</script><b>" not in p and "<!--<script>" not in p,
      "id=\"strip\"" in p and "#savebar" in p and ".tl-ship" not in p
      and all(s in p for s in (".lanes", ".ladder", ".shiplist", ".facts", ".yolo-list")),
      "window.KDC" in p and ".dq .opts" in p and p.index("window.KDC") < p.index("var kdc = window.KDC"))
PY
check "$(python3 "$T/page.py" "$B" "$T/state.json" 2>&1)" "True True True 1 True True True True" \
  "every slot filled, the stream meta kept, the foundation in, S12's CSS rules inlined, one snapshot that reads back as the state, a title's </script> and <!--<script> escaped, a {{STATE}} in a title left as text; keel's decision component (S8's seams) inlined before board.js (S11)"
cat > "$T/porthole_css.py" <<'PY'
import re, sys
from pathlib import Path
css = (Path(sys.argv[1]) / "board.css").read_text()
dq = re.search(r"#main\s+\.dq\s*\{([^}]*)\}", css)
foc = re.search(r"#main\s+\.dq\.focus\s*\{([^}]*)\}", css)
# main's tab bar (nightly-red-1110) stacks icon over label up to 920 px, which replaced S11's 521-760 row without icons
mid = re.search(r"@media\s*\(max-width:\s*920px\)\s*\{(.*?)\n\}", css, re.S)
print(bool(dq and "box-shadow: none" in dq.group(1)),
      bool(foc and "border-radius: 30px" in foc.group(1) and "inset 0 0 0 5px var(--wash)" in foc.group(1)),
      bool(mid and "flex-direction: column" in mid.group(1) and ".tab .ic { display: none" not in css))
PY
check "$(python3 "$T/porthole_css.py" "$B" 2>&1)" "True True True" \
  "board.css resets Porthole's card rim on unfocused rows, gives focused rows Porthole's 30px wash card, and stacks every tab's icon over its label up to 920px, never hiding an icon"
cat > "$T/fallback.py" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
import helm_render as h
st = json.load(open(sys.argv[2]))
h._KEEL[:] = [None]
a = h.board_page(st, "t")
h._KEEL[:] = []
h.BOARD_FILES = ("board.html", "board.css", "board_voice.js", "board_idea.js", "no-such-board.js")
b = h.board_page(st, "t")
print("S.header.ops_stale?'stale':''" in a, "S.header.ops_stale?'stale':''" in b)
PY
out=$(python3 "$T/fallback.py" "$B" "$T/state.json" 2>"$T/fallback.err")
check "$out $(grep -c 'the plain page' "$T/fallback.err")" "True True 2" \
  "no keel, or a shell file that will not read: the plain page, said on stderr at every render, never a traceback"
cat > "$T/overview.py" <<'PY'
import sys, os
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
st = h.overview_state()
h.overview()
page = (h.cache_root() / "overview" / "index.html").read_text()
print('id="strip"' in page and 'id="tabbar"' in page, st["header"]["ratio"])
PY
check "$(python3 "$T/overview.py" "$B" 2>&1 | tail -1)" "True 0.0166" \
  "overview() writes the shell; the header's ratio is the core's cost_ratio, read from the suite's ratio file"

echo "step 2 on the local page: the server renders the whole doc from disk (S11, the doc's D4 answered C)"
H0="$HOME"   # the suite's moved HOME, where the doc's worktree sits
mkdir -p "$H0/wt/docs" "$T/cache/overview"
git -c init.defaultBranch=main init -q "$H0/wt"   # /doc names a worktree's own checkout through git (the fix round's review)
printf '%s\n' '# A doc on disk' '' '- **D1 — Which road**' '  - A — fast' '  - B — safe' '' '  Reversible: yes' '' '  ➤ Recommended: A' '' '  ➤ Answer:' > "$H0/wt/docs/d.md"
printf '%s' '{"queue": {"docs": [{"key": "demo@claude/x:docs/d.md", "repo": "demo", "branch": "claude/x", "rel": "docs/d.md", "worktree": "wt"},
  {"key": "demo@claude/y:../../outside.md", "repo": "demo", "branch": "claude/y", "rel": "../../outside.md", "worktree": "wt"}]}}' > "$T/cache/overview/state.json"
printf 'secret\n' > "$T/outside.md"
cat > "$T/docroute.py" <<'PY'
import sys, re, threading, time, urllib.request, urllib.parse, socket
sys.path.insert(0, sys.argv[1])
import helm_render as h
root = h.cache_root()
ok = h.doc_fragment(root, "k=" + urllib.parse.quote("demo@claude/x:docs/d.md"))
none = h.doc_fragment(root, "k=nope")
out = h.doc_fragment(root, "k=" + urllib.parse.quote("demo@claude/y:../../outside.md"))
print(ok[0], "A doc on disk" in ok[1] and "Which road" in ok[1] and "This frame saves nothing" in ok[1] and ".cmode { display: none" in ok[1], none[0], out[0], "secret" not in out[1],
      # the frame runs no script: the board's theme and the embed class are set on the page (round 1's review)
      ok[1].startswith('<!doctype html><html class="embed"') and '<base target="_blank">' in ok[1] and 'href="#' in ok[1] and not re.search(r'<a\b(?![^>]*\btarget=)[^>]*\bhref="#', ok[1]) and '<html class="embed" data-theme="dark">' in h.doc_fragment(root, "k=" + urllib.parse.quote("demo@claude/x:docs/d.md") + "&theme=dark")[1] and '<html class="embed" data-theme="dark" data-night>' in h.doc_fragment(root, "k=" + urllib.parse.quote("demo@claude/x:docs/d.md") + "&theme=night")[1]
      and 'data-theme' not in h.doc_fragment(root, "k=" + urllib.parse.quote("demo@claude/x:docs/d.md") + "&theme=%22x")[1].split("</style>")[0])
sk = socket.socket(); sk.bind(("127.0.0.1", 0)); port = sk.getsockname()[1]; sk.close()
threading.Thread(target=h.serve, args=(root, port, 4), daemon=True).start()
time.sleep(0.4)
r = urllib.request.urlopen("http://127.0.0.1:%d/doc?k=%s" % (port, urllib.parse.quote("demo@claude/x:docs/d.md")), timeout=20)
print(r.status, r.headers.get("Content-Type"), "Which road" in r.read().decode())
PY
check "$(python3 "$T/docroute.py" "$B" 2>&1 | tail -2)" "200 True 404 404 True True
200 text/html; charset=utf-8 True" \
  "the whole doc from the worktree's file through keel's build, read-only (its bar and mode switch hidden, one line says the board answers); a doc the board does not list is refused, and so is a path that climbs out of its worktree; served at /doc by helm open's server"
# the git road: a branch this checkout knows only as origin's (another host's run), read as the poll read it; the frame
# tiered as the rows are, by keel's held classes alone (main retired the repo's physical line, keel's c9afa738f)
G=(git -c user.name=t -c user.email=t@t)
git init -q -b main "$T/up" && "${G[@]}" -C "$T/up" commit -q --allow-empty -m main && git -C "$T/up" checkout -q -b claude/other/2026-11-01-z \
  && mkdir -p "$T/up/docs" && cp "$H0/wt/docs/d.md" "$T/up/docs/r.md" && git -C "$T/up" add -A && "${G[@]}" -C "$T/up" commit -qm doc \
  && git -C "$T/up" checkout -q main && git clone -q "$T/up" "$T/down" 2>/dev/null
check "$(git -C "$T/down" branch --list 'claude/*' | wc -l | tr -d ' ') $(git -C "$T/down" branch -r --list 'origin/claude/*' | wc -l | tr -d ' ')" "0 1" \
  "the git road's fixture: the clone knows the doc's branch only as origin's"
cat > "$T/gitroad.py" <<'PY'
import json, sys, urllib.parse
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
root = h.cache_root()
st = json.loads((root / "overview" / "state.json").read_text())
st["queue"]["docs"].append({"key": "demo@claude/other/2026-11-01-z:docs/r.md", "repo": "demo", "branch": "claude/other/2026-11-01-z", "rel": "docs/r.md"})
(root / "overview" / "state.json").write_text(json.dumps(st))
helmlib.repo_tops = lambda: {"demo": [sys.argv[2]]}
code, page = h.doc_fragment(root, "k=" + urllib.parse.quote("demo@claude/other/2026-11-01-z:docs/r.md"))
print(code, "Which road" in page, 'data-tier="safe"' in page and 'data-tier="held"' not in page)
PY
check "$(python3 "$T/gitroad.py" "$B" "$T/down" 2>&1 | tail -1)" "200 True True" \
  "a branch only on origin is read from origin's copy, and the frame tiers its item as the rows do (Reversible yes: safe; no physical hold)"

# A branch created after the clone is invisible to its refs. The real poll fetches only its mirror, and a click
# must read the same doc, including later updates when a checkout ref exists but is stale.
git -C "$T/up" checkout -q -b claude/late/2026-11-01-doc \
  && mkdir -p "$T/up/docs" && cp "$H0/wt/docs/d.md" "$T/up/docs/late.md" \
  && git -C "$T/up" add -A && "${G[@]}" -C "$T/up" commit -qm late
cat > "$T/mirrorroad.py" <<'PY'
import importlib.machinery, json, subprocess, sys, urllib.parse
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
ask = importlib.machinery.SourceFileLoader("ask_board_test", str(Path(sys.argv[1]) / "ask")).load_module()
down = Path(sys.argv[2])
helmlib.repo_tops = lambda: {down.name: [down]}
helmlib.repo_prs = lambda top: []
rows = ask.scan_repo(down, h._keel())
branch = "claude/late/2026-11-01-doc"
row = next(r for r in rows if r["branch"] == branch and r["item"] == "D1")
row.update(kind="ask", column=h.board_columns()[0])
st = {"queue": h.decide_queue([row])[0]}
root = h.cache_root()
(root / "overview" / "state.json").write_text(json.dumps(st))
query = "k=" + urllib.parse.quote(st["queue"]["docs"][0]["key"])
refs = subprocess.check_output(["git", "-C", str(down), "for-each-ref", "--format=%(refname)"]).decode()
code, page = h.doc_fragment(root, query)
print(branch not in refs, not row.get("worktree"), code, "A doc on disk" in page, (row.get("tier") or [None])[0] == "safe" and 'data-tier="safe"' in page)
# Leave a stale checkout ref, then update only the mirror on the next poll.
subprocess.run(["git", "-C", str(down), "fetch", "-q", "origin"], check=True)
doc = Path(sys.argv[3]) / "docs" / "late.md"
doc.write_text(doc.read_text().replace("A doc on disk", "A newer doc in the mirror"))
subprocess.run(["git", "-C", sys.argv[3], "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "newer"], check=True)
ask.scan_repo(down, h._keel())
code, page = h.doc_fragment(root, query)
print(code, "A newer doc in the mirror" in page, "A doc on disk" not in page)
print(helmlib.ask_mirror(down) != helmlib.ask_mirror(down.parent / "twin" / down.name))
PY
check "$(python3 "$T/mirrorroad.py" "$B" "$T/down" "$T/up" 2>&1)" "True True 200 True True
200 True True
True" \
  "a new branch read by ask poll opens from its mirror before any checkout fetch; a stale checkout ref cannot override its newer doc; same-name checkouts have separate mirrors"

# the landing's review, round 2: /doc fails closed as K6 does; a relay's standing record is no ship; a nested repo's
# docs find their ship and mode through its checkout's path
cat > "$T/round2.py" <<'PY'
import os, sys, urllib.parse
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
root = h.cache_root()
q = "k=" + urllib.parse.quote("demo@claude/x:docs/d.md")
real_unread, real_guarded, real_strips = helmlib.guard_unread, helmlib.guarded, helmlib.board_strips
helmlib.guard_unread = lambda *a, **k: True
unread = h.doc_fragment(root, q)
helmlib.guard_unread = lambda *a, **k: False
helmlib.guarded = lambda r, **k: str(r) == "demo"
named = h.doc_fragment(root, q)
helmlib.guarded = lambda r, **k: "guardedtop" in Path(str(r)).parts   # a folder above the worktree only, never the repo's name
gq = "k=" + urllib.parse.quote("demo@claude/g:docs/g.md")
above = h.doc_fragment(root, gq)
oq = "k=" + urllib.parse.quote("demo@claude/o:docs/o.md")
outside = h.doc_fragment(root, oq)   # the checkout is under guardedtop, its worktree elsewhere
# a checkout cloned with a separate git dir: git names no checkout, so the poll's checkouts of the name must claim it
sq = "k=" + urllib.parse.quote("demo@claude/s:docs/s.md")
sep_top = Path(os.environ["HOME"]) / "guardedtop" / "demo-s"
real_tops = helmlib.repo_tops
helmlib.repo_tops = lambda: {}
sep_none = h.doc_fragment(root, sq)[0]   # no checkout claims it: fails closed
helmlib.repo_tops = lambda: {"demo": [sep_top]}
sep_guarded = h.doc_fragment(root, sq)[0]
helmlib.board_strips = lambda: False   # the owner's own board (no `strip` word): this server still frames neither guarded doc
own_g, own_o = h.doc_fragment(root, gq), h.doc_fragment(root, oq)
helmlib.board_strips = real_strips
helmlib.guarded = lambda r, **k: False
open_ = h.doc_fragment(root, gq)   # the same doc with nothing guarded: the worktree road serves it, so the 404 above is the guard's
open_o = h.doc_fragment(root, oq)
sep_open = h.doc_fragment(root, sq)
helmlib.repo_tops = real_tops
helmlib.guard_unread, helmlib.guarded = real_unread, real_guarded
nested = "/x/projects/lab/identity"
plans = {"asks-1": {"id": "asks-1", "topic": "Standing asks", "standing_asks": True,
                    "tasks": {"ask": {"repo": nested, "branch": "claude/s"}}},
         "p1": {"id": "p1", "topic": "ship one", "tasks": {"t": {"repo": nested, "branch": "claude/n"}}}}
helmlib.list_plans = lambda: list(plans)
helmlib.load_plan = lambda pid: plans.get(pid)
helmlib.repo_tops = lambda: {"identity": [Path(nested)]}
helmlib.branch_mode = lambda b, r: ("yolo", "") if (b, r) == ("claude/n", nested) else (None, "no sent task")
# two checkouts named demo2, one branch name: p1's task in twinB (yolo), p2's in twinA (ask); a doc's ship and mode from one plan
tA, tB = "/x/twinA/demo2", "/x/twinB/demo2"
plans.update({"p1": {"id": "p1", "topic": "ship one", "tasks": {"t": {"repo": nested, "branch": "claude/n"}, "u": {"repo": tB, "branch": "claude/b"}}},
              "p2": {"id": "p2", "topic": "ship two", "tasks": {"t": {"repo": tA, "branch": "claude/b"}}}})
helmlib.repo_tops = lambda: {"identity": [Path(nested)], "demo2": [Path(tA), Path(tB)]}
modes = {("claude/n", nested): ("yolo", ""), ("claude/b", tB): ("yolo", "ship p1"), ("claude/b", tA): ("ask", "ship p2")}
helmlib.branch_mode = lambda b, r: modes.get((b, str(r)), (None, "no sent task"))
card = {"kind": "ask", "column": h.board_columns()[0], "key": "demo2@claude/b:docs/t.md#D1", "item": "D1", "rel": "docs/t.md",
        "repo": "demo2", "branch": "claude/b", "title": "Twin?"}
tw = h.decide_queue([card])[0]["docs"][0]
twin = "%s %s %s" % (tw["ship_id"], tw["mode"], h.decide_queue([dict(card, plan_id="p2", plan="ship two")])[0]["docs"][0]["mode"])
# a plan that names no repo: its branch's doc in one repo is its ship's; in two repos, neither (never a guess between two)
plans["p3"] = {"id": "p3", "topic": "ship three", "tasks": {"t": {"branch": "claude/shared"}}}
one = dict(card, key="demo2@claude/shared:docs/a.md#D1", branch="claude/shared", rel="docs/a.md")
two = dict(one, key="identity@claude/shared:docs/b.md#D1", repo="identity", rel="docs/b.md")
alone = [d.get("ship_id") for d in h.decide_queue([one])[0]["docs"]]
both = [d.get("ship_id") for d in h.decide_queue([one, two])[0]["docs"]]
# a doc whose first card names no ship and whose later card does: the later card's ship, whatever the order
d1 = dict(card, key="demo2@claude/z:docs/e.md#D1", branch="claude/z", rel="docs/e.md")
d2 = dict(d1, key="demo2@claude/z:docs/e.md#D2", item="D2", plan_id="p2", plan="ship two")
order = [h.decide_queue(cs)[0]["docs"][0].get("ship_id") for cs in ([d1, d2], [d2, d1])]
twin += " %s %s %s" % (alone, both, order)
print(unread[0], "A doc on disk" not in unread[1], named[0], h.doc_ship("claude/s", "identity"),
      h.doc_ship("claude/n", "identity"), h.doc_mode("claude/n", "identity"), above[0], "A guarded doc" not in above[1],
      open_[0], "A guarded doc" in open_[1], outside[0], "An outside doc" not in outside[1], open_o[0], "An outside doc" in open_o[1], twin, sep_none, sep_guarded, sep_open[0],
      own_g[0], "A guarded doc" in own_g[1], own_o[0], "An outside doc" in own_o[1])
PY
mkdir -p "$H0/guardedtop/demo-g/docs"
git -c init.defaultBranch=main init -q "$H0/guardedtop/demo-g"
printf '%s\n' '# A guarded doc' > "$H0/guardedtop/demo-g/docs/g.md"
# a worktree outside its guarded checkout's folder: its own path names no guarded part
mkdir -p "$H0/guardedtop/demo-o/docs"
printf '%s\n' '# An outside doc' > "$H0/guardedtop/demo-o/docs/o.md"
git -c init.defaultBranch=main init -q "$H0/guardedtop/demo-o" && "${G[@]}" -C "$H0/guardedtop/demo-o" add -A \
  && "${G[@]}" -C "$H0/guardedtop/demo-o" commit -qm doc && git -C "$H0/guardedtop/demo-o" worktree add -q "$H0/elsewhere/demo-o-x" -b claude/o
mkdir -p "$H0/guardedtop/demo-s/docs" "$H0/gitdirs"
printf '%s\n' '# A separate doc' > "$H0/guardedtop/demo-s/docs/s.md"
git -c init.defaultBranch=main init -q --separate-git-dir="$H0/gitdirs/demo-s.git" "$H0/guardedtop/demo-s" && "${G[@]}" -C "$H0/guardedtop/demo-s" add -A \
  && "${G[@]}" -C "$H0/guardedtop/demo-s" commit -qm doc && git -C "$H0/guardedtop/demo-s" worktree add -q "$H0/elsewhere/demo-s-x" -b claude/s
python3 - "$T/cache/overview/state.json" <<'PY'
import json, sys
st = json.load(open(sys.argv[1]))
st["queue"]["docs"].append({"key": "demo@claude/s:docs/s.md", "repo": "demo", "branch": "claude/s", "rel": "docs/s.md",
                            "worktree": "elsewhere/demo-s-x"})
st["queue"]["docs"].append({"key": "demo@claude/g:docs/g.md", "repo": "demo", "branch": "claude/g", "rel": "docs/g.md",
                            "worktree": "guardedtop/demo-g"})
st["queue"]["docs"].append({"key": "demo@claude/o:docs/o.md", "repo": "demo", "branch": "claude/o", "rel": "docs/o.md",
                            "worktree": "elsewhere/demo-o-x"})
json.dump(st, open(sys.argv[1], "w"))
PY
check "$(python3 "$T/round2.py" "$B" 2>&1 | tail -1)" "404 True 404 (None, None) ('ship one', 'p1') yolo 404 True 200 True 404 True 200 True p1 yolo ask ['p3'] [None, None] ['p2', 'p2'] 404 404 200 404 False 404 False" \
  "/doc refuses under guard_unread, for a guarded repo, for a worktree under a guarded folder whose repo name is open and for a worktree outside its guarded checkout (a separate git dir's through the poll's checkouts, failing closed), where the board strips guarded cards, and on the owner's own board too: the local server answers any process on the host (the confidential-cards review, round 2); a standing-asks record is no ship; a nested repo's doc finds its ship and mode; twin checkouts give a doc its ship's own mode; a repo-less task claims a branch's doc in one repo only; a later card naming the ship fills its doc"

# the landing's review: a framed doc's relative links resolve from its file; another checkout's live server is reused, never
# killed; a tier that moves without the hash redeploys; a doc's ship comes from its branch when no card of it carries one
printf '%s\n' '# A linked doc' '' 'See [the other doc](other.md).' > "$H0/wt/docs/l.md"
printf '%s\n' '# The other doc' > "$H0/wt/docs/other.md"
cat > "$T/fixes.py" <<'PY'
import json, os, sys, urllib.parse
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
root = h.cache_root()
st = json.loads((root / "overview" / "state.json").read_text())
st["queue"]["docs"].append({"key": "demo@claude/x:docs/l.md", "repo": "demo", "branch": "claude/x", "rel": "docs/l.md", "worktree": "wt"})
(root / "overview" / "state.json").write_text(json.dumps(st))
code, page = h.doc_fragment(root, "k=" + urllib.parse.quote("demo@claude/x:docs/l.md"))
links = code == 200 and ">the other doc<" in page and ">See [the other doc](other.md)" not in page   # data-q keeps the source
pf = root / ".server.json"
keep = pf.read_text() if pf.exists() else None
pf.write_text(json.dumps({"pid": os.getpid(), "port": 1, "code": "older", "script": str(Path(sys.argv[1]) / "board.js")}))
reused = h.open_page().startswith("http://localhost:1/") and json.loads(pf.read_text())["pid"] == os.getpid()
# round 2: this checkout's older server that cannot be stopped (here: a live pid that is no serve, a port that answers) is
# reused, never a second server on a new port; the code stamp covers helmlib and keel as well as this file
import socket
# a backlog for every probe: _take_port's connect and open_page's _answers both queue here unaccepted, and with one slot
# the second timed out under load (a full suite's run, 2 of 3)
lst = socket.socket(); lst.bind(("127.0.0.1", 0)); lst.listen(16); lport = lst.getsockname()[1]
pf.write_text(json.dumps({"pid": os.getpid(), "port": lport, "code": "older", "script": str((Path(sys.argv[1]) / "helm_render.py").resolve())}))
kept_old = h.open_page().startswith("http://localhost:%d/" % lport) and json.loads(pf.read_text())["pid"] == os.getpid()
lst.close()
fake = Path(sys.argv[2]); fake.write_text("one")
helmlib.peer = lambda name: fake
s1 = h._code_stamp(str(Path(sys.argv[1]) / "helm_render.py")); fake.write_text("two")
reused = reused and kept_old and s1 != h._code_stamp(str(Path(sys.argv[1]) / "helm_render.py"))
# an unattended run neither starts nor replaces the server: one it started would carry its marker into every drain, and
# autofinish-run refuses each land an unattended caller hands on (the landing's review)
pf.write_text(json.dumps({"pid": 2 ** 22 + 12345, "port": 1, "code": "older"}))
os.environ["REGATTA_UNATTENDED"] = "1"
try:
    reused = reused and h.open_page() == "" and json.loads(pf.read_text())["pid"] == 2 ** 22 + 12345
finally:
    os.environ.pop("REGATTA_UNATTENDED", None)
if keep is None:
    pf.unlink()
else:
    pf.write_text(keep)
own = h.board_columns()[0]
card = {"column": own, "kind": "ask", "key": "k#D1", "hash": "h", "title": "t", "tier": ["safe", ""], "rec": "A"}
sig = lambda c: h.board_sig({"columns": [{"name": own, "cards": [c]}], "header": {}, "later": []})
moved = sig(card) != sig(dict(card, tier=["yours", "reopened"]))
helmlib.list_plans = lambda: ["p1"]
helmlib.load_plan = lambda pid: {"id": "p1", "topic": "Board refresh", "repo": "demo", "tasks": {"t1": {"branch": "claude/s", "repo": "demo"}}}
row = {"column": own, "kind": "ask", "key": "demo@claude/s:docs/s.md#D2", "item": "D2", "rel": "docs/s.md", "repo": "demo", "branch": "claude/s", "line": 3}
d = h.decide_queue([row])[0]["docs"][0]
print(links, reused, moved, d.get("ship_id"), d.get("ship"))
PY
check "$(python3 "$T/fixes.py" "$B" "$T/fake-keel" 2>&1 | tail -1)" "True True True p1 Board refresh" \
  "the frame resolves a doc's relative links; another checkout's live server is reused, and so is this one's that cannot be stopped; the code stamp follows keel; keel's tier moving alone redeploys; a poll-only doc on a ship's branch keeps its ship"

# the S12 merge's landing review: card_hash keeps main's keys (S11's tier and rec in it moved every hashless card's digest,
# bringing back every Later row), and a doc whose card a compiled ship joined is named by its plan
cat > "$T/cardhash.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
keys = h.CARD_HASH_KEYS == ("column", "kind", "repo", "ref", "url", "doc", "session", "run", "course", "github", "guarded",
                            "hash", "recommended", "reversible", "reopened", "plan_id", "plan_ids")
helmlib.list_plans = lambda: []
helmlib.load_plan = lambda pid: {"id": pid, "topic": "Compiled ship"}
own = h.board_columns()[0]
row = {"column": own, "kind": "ask", "key": "demo@claude/c:docs/c.md#D1", "item": "D1", "rel": "docs/c.md", "repo": "demo",
       "branch": "claude/c", "line": 3, "plan_id": "cp", "plan_ids": ["cp"]}
d = h.decide_queue([row])[0]["docs"][0]
# S6 moved a card digest's prefix from `c` to `k`: a done row main wrote (`c` + the same 15 hex) still holds its unchanged
# PR card, a row of another digest does not, and a guarded placeholder's salted hash is what main made (S6's landing review)
pr = {"column": own, "kind": "pr", "key": "pr:https://github.com/o/demo/pull/7", "url": "https://github.com/o/demo/pull/7", "title": "A PR"}
ch = h.card_hash(pr)
old_row = {"key": pr["key"], "hash": "c" + ch[1:], "kind": "done", "until": None, "at": "t"}
held_old = len(h.decide_queue([pr], [old_row])[1])
held_other = len(h.decide_queue([pr], [dict(old_row, hash="c" + ("0" if ch[1] != "0" else "1") + ch[2:])])[1])
import hashlib
_, g = h.guarded_digests(pr, "salt")
g_main = "g" + hashlib.sha256(("salt" + "\0" + "c" + ch[1:] + "\0" + pr["key"]).encode()).hexdigest()[:15]
print(keys, d.get("ship"), d.get("ship_id"), ch[0], held_old, held_other, g == g_main)
PY
check "$(python3 "$T/cardhash.py" "$B" 2>&1 | tail -1)" "True Compiled ship cp k 1 0 True" \
  "card_hash reads main's keys, never S11's tier and rec; a doc whose card only a compiled ship joined takes the plan's title; a Later row main wrote still holds its card"
# one origin for this browser's picks: a new server takes the recorded port; a pid that is not this file's serve is never
# stopped (round 3: a new port stranded helm-drafts, which localStorage keeps per origin)
cat > "$T/port.py" <<'PY'
import os, socket, subprocess, sys
sys.path.insert(0, sys.argv[1])
import helm_render as h
sk = socket.socket(); sk.bind(("127.0.0.1", 0)); free = sk.getsockname()[1]; sk.close()
a = h._take_port({"pid": os.getpid(), "port": free}, h.cache_root())
held = socket.socket(); held.bind(("127.0.0.1", 0)); busy = held.getsockname()[1]
b = h._take_port({"pid": os.getpid(), "port": busy}, h.cache_root())
orig = subprocess.run
def _denied(*_a, **_kw): raise PermissionError(1, "Operation not permitted")
subprocess.run = _denied
try:
    c = h._take_port({"pid": os.getpid(), "port": free}, h.cache_root())
    d = h._take_port({"pid": os.getpid(), "port": busy}, h.cache_root())
finally:
    subprocess.run = orig
print(a == free, b != busy and b > 0, c == free, d != busy and d > 0)
PY
check "$(python3 "$T/port.py" "$B" 2>&1 | tail -1)" "True True True True" \
  "a new server takes the recorded port; one still held by a process that is not this file's serve (or when ps is denied) is left alone and a free port taken"
# the S11 render pass's review: a server that has served a request leaves a TIME_WAIT, and a probe bind without
# SO_REUSEADDR read the port busy for about 30 s, so the restart moved to a new origin
cat > "$T/served.py" <<'PY'
import subprocess, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h
root = h.cache_root(); root.mkdir(parents=True, exist_ok=True); (root / "ping.txt").write_text("ok")
ready, errors = root / "served.port", root / "served.err"
ready.unlink(missing_ok=True)
# The child binds port 0 and reports the port it owns: no gap for another test's bind.
# Keep the real serve argv so _take_port still verifies ownership through ps.
child = '''import http.server, runpy, sys
from pathlib import Path
script, verb, root, port, ready = sys.argv[1:]
original = http.server.ThreadingHTTPServer
def bound(*args, **kwargs):
    server = original(*args, **kwargs)
    Path(ready).write_text(str(server.server_port))
    return server
http.server.ThreadingHTTPServer = bound
sys.argv = [script, verb, root, port]
runpy.run_path(script, run_name="__main__")
'''
with errors.open("w") as err:
    p = subprocess.Popen([sys.executable, "-c", child, str(Path(sys.argv[1]) / "helm_render.py"),
                          "serve", str(root), "0", str(ready)], stdout=subprocess.DEVNULL, stderr=err,
                         start_new_session=True)
served = False
try:
    deadline = time.monotonic() + 30
    local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < deadline and p.poll() is None:
        try:
            port = int(ready.read_text())
            served = local.open("http://127.0.0.1:%d/ping.txt" % port, timeout=1).read() == b"ok"
            if served:
                break
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    if not served:
        raise RuntimeError("server did not serve within 30 s (exit %s): %s" % (p.poll(), errors.read_text()))
    got = h._take_port({"pid": p.pid, "port": port}, root)
finally:
    if p.poll() is None:
        p.kill()
    p.wait()
print(served, got == port)
PY
check "$(python3 "$T/served.py" "$B" 2>&1)" "True True" \
  "a server that served a request is replaced on its own port, its TIME_WAIT no holder"
# round 2: with SO_REUSEADDR a loopback bind shares a port a live wildcard listener holds (macOS), so a port anything
# answers on is never taken
cat > "$T/wild.py" <<'PY'
import os, socket, sys
sys.path.insert(0, sys.argv[1])
import helm_render as h
w = socket.socket(); w.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); w.bind(("0.0.0.0", 0)); w.listen(1); port = w.getsockname()[1]
got = h._take_port({"pid": os.getpid(), "port": port}, h.cache_root())
w.close()
print(got != port and got > 0)
PY
check "$(python3 "$T/wild.py" "$B" 2>&1 | tail -1)" "True" \
  "a port a live wildcard listener answers on is never taken: a fresh one is"
cat > "$T/ship_deploy.py" <<'PY'
import sys, time, os
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, leaselib
os.environ.pop("PLAN_NO_DEPLOY", None)
now = time.time()
leaselib.read = lambda _: {"holder": "skipper · lab", "until": now + 60}
st = {"kind": "overview", "header": {"needs_owner": 0, "owner": "Sam"}, "columns": [],
      "timeline": [{"id": "p", "mode": "default", "bars": [
          {"id": "s1", "status": "running", "progress": "writing tests"}]}]}
def sample(at):
    st["as_of"] = at
    st["timeline"][0].update(skipper=h.skipper_on_watch({"id": "p"}, at), ladder={"eta": at + 100})
sample(now)
h.overview_state = lambda: st
h.board_page = lambda *_, **_k: "page"
h.cache_root = lambda: Path(sys.argv[2])
h.budget_hold = lambda _: None
calls = []
def deploy(*_, **kw):
    calls.append(h.board_sig(st))
    return "u1", "https://example.invalid/board"
h.deploy_dir = deploy
h.overview(deploy=True)
sample(now + 10); h.overview(deploy=True)
assert len(calls) == 1, "clock changes redeployed an unchanged board"
st["timeline"][0]["mode"] = "ask"; h.overview(deploy=True)
assert len(calls) == 2, "a mode change did not redeploy"
sample(now + 61); h.overview(deploy=True)
assert len(calls) == 3, "a lapsed lease did not redeploy"
h.overview(deploy=True)
assert len(calls) == 3, "an unchanged lapsed lease redeployed again"
st["timeline"][0]["bars"][0]["progress"] = "tests passed"; h.overview(deploy=True)
assert len(calls) == 4, "a progress-only report did not redeploy"
h.overview(deploy=True)
assert len(calls) == 4, "an unchanged progress report redeployed again"
st["timeline"][0]["ladder"]["due"] = now + 86400; h.overview(deploy=True)
assert len(calls) == 5, "a due date set with no card moving did not redeploy"
st["timeline"][0]["ladder"]["eta"] = now + 999; h.overview(deploy=True)
assert len(calls) == 5, "a projected ETA alone redeployed"
print("PASS")
PY
check "$(python3 "$T/ship_deploy.py" "$B" "$T/ship-deploy" 2>&1)" "PASS" \
  "unchanged cards under an hour: mode changes, lease lapses, progress-only reports and a due date set redeploy; clocks, a projection and repeated samples do not"

cat > "$T/compiled.py" <<'PY'
import json, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
root = (Path.home() / sys.argv[2]).resolve(); doc = root / "docs/course.md"   # argv[2]: a folder under the moved HOME
doc.parent.mkdir(parents=True)
doc.write_text("# Compiled course\n\n## Decisions\n\n- **D1 — A one-way pick?**\n  - A — proceed\n\n  Reversible: no\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n## Action plan\n\n- **S1 — build** · session `worker` · after: D1 · status: not started\n")
cli = [sys.executable, str(Path(sys.argv[1]).parent / "libexec/helm")]
for pid in ("compiled0", "compiled1"):
    for args in (("ship", "course", "--id", pid), ("compile", pid, str(doc))):
        subprocess.run(cli + list(args), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
assert all(not t["asks"] for pid in helmlib.list_plans() for t in helmlib.state(pid)["tasks"])
cache = Path(os.environ["ASK_CACHE_DIR"]); cache.mkdir(parents=True, exist_ok=True)
row = dict(repo="demo", branch="claude/course", rel="docs/course.md", item="D1", title="A one-way pick?",
           reversible="no", recommended="A", t=1800000000)
# The poll records HOME-relative worktrees; the board runs from this checkout, elsewhere.
for worktree in (str(root.relative_to(Path.home().resolve())), str(root)):
    row["worktree"] = worktree
    (cache / "asks.json").write_text(json.dumps({"asks": [row]}))
    st = h.overview_state()
    asks = [c for col in st["columns"] for c in col["cards"] if c["kind"] == "ask"]
    assert len(asks) == 1 and asks[0].get("plan_id") == "compiled0" and asks[0].get("plan_ids") == ["compiled0", "compiled1"], asks
    assert asks[0]["key"] == "demo@claude/course:docs/course.md#D1" and not st["timeline"][0]["bars"][0]["flags"]
before = h.board_sig(st); asks[0]["plan_ids"].pop()
assert h.board_sig(st) != before, "a document moving between ships must redeploy"
asks[0]["plan_ids"].append("compiled1")
# Other checkouts and guarded documents never acquire a ship through this join.
other = dict(asks[0], worktree=str(root / "other")); other.pop("plan_ids"); other.pop("plan_id")
guarded = dict(other, worktree=str(root), guarded=True)
h.link_compiled_asks([other, guarded], {str(doc): ["compiled0"]})
assert "plan_id" not in other and "plan_ids" not in guarded
# Give the browser a real compile/poll card, keeping its seventeen-ship layout fixture.
fixture = json.loads(Path(sys.argv[3]).read_text())
fixture["compiled_pick"] = dict(asks[0], plan_id="ship1", plan_ids=["ship0", "ship1"], key="compiled-pick")
Path(sys.argv[3]).write_text(json.dumps(fixture))
print("PASS")
PY
check "$(python3 "$T/compiled.py" "$B" projects/demo "$T/state.json" 2>&1 | tail -1)" "PASS" \
  "a polled D1 with a HOME-relative or absolute worktree belongs to both compiled ships; another checkout and a guarded doc do not join"

echo "document feedback: Course merge, branch commit, viewer checks and event replay"
cat > "$T/feedback.py" <<'PY'
import io, json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helmlib, helm_render as h
work = Path(sys.argv[2]); work.mkdir(parents=True, exist_ok=True)
k = h._keel()
os.environ["HELM_ACTIONS_FILE"] = str(work / "actions.jsonl")
os.environ["HELM_HAIL"] = str(work / "absent-hail")
G = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
queue = work / "queue-empty"
queue.write_text("#!/bin/sh\nprintf '%s\\n' '{\"entries\": [], \"unreadable\": false, \"why\": [], \"bad_stores\": []}'\n")
queue.chmod(0o755)
os.environ["ASK_DISPATCH_QUEUE"] = str(queue)
h.act_drain_fresh = lambda root_p, timeout=900, verified=(): h.act_drain(root=root_p, verified=set(verified))   # the real one hands the POST's ids on (engine-room S5)
doc_text = (
    "# S4 course\n\n## Decisions\n\n"
    "- **D1 — First pick?**\n  - A — fast\n  - B — safe\n\n  Reversible: yes\n\n  ➤ Recommended: A — fast\n\n  ➤ Answer:\n\n"
    "- **D2 — Second pick?**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: B — two\n\n  ➤ Answer:\n\n"
    "- **D3 — Third pick?**\n  - A — alpha\n  - B — beta\n\n  Reversible: yes\n\n  ➤ Recommended: A — alpha\n\n  ➤ Answer:\n"
)

_, decs = helmlib.doc_decisions(k, doc_text)
def call_http(method, path, headers=None, body=b""):
    req = H.__new__(H)
    req.path = path
    req.command = method
    req.headers = headers or {}
    req.rfile = io.BytesIO(body)
    req.wfile = io.BytesIO()
    status, resp_headers = [None], {}
    req.send_response = lambda code, *_: status.__setitem__(0, code)
    req.send_header = lambda k, v: resp_headers.__setitem__(k, v)
    req.end_headers = lambda: None
    if method == "GET":
        req.do_GET()
    else:
        req.do_POST()
    return status[0], req.wfile.getvalue().decode("utf-8")

# Document feedback: POST and room roads reuse keel's merge and commit, independent of D-item answers.
fb_repo = work / "feedback" / "demo"
fb_branch = "claude/test/feedback"
fb_origin = work / "feedback-origin.git"
subprocess.run(G + ["init", "-q", "--bare", str(fb_origin)], check=True)
subprocess.run(G + ["init", "-q", "-b", "main", str(fb_repo)], check=True)
subprocess.run(G + ["-C", str(fb_repo), "commit", "-q", "--allow-empty", "-m", "base"], check=True)
subprocess.run(G + ["-C", str(fb_repo), "checkout", "-qb", fb_branch], check=True)
(fb_repo / "docs").mkdir()
(fb_repo / "docs/d.md").write_text(doc_text)
subprocess.run(G + ["-C", str(fb_repo), "add", "docs/d.md"], check=True)
subprocess.run(G + ["-C", str(fb_repo), "commit", "-q", "-m", "doc"], check=True)
subprocess.run(G + ["-C", str(fb_repo), "remote", "add", "origin", str(fb_origin)], check=True)
subprocess.run(G + ["-C", str(fb_repo), "push", "-q", "origin", "main", fb_branch], check=True)
subprocess.run(G + ["-C", str(fb_repo), "checkout", "-q", "main"], check=True)
fb_key = "demo@%s:docs/d.md" % fb_branch
fb_root = work / "cache-feedback"; fb_root.mkdir()
old_tops, old_room = helmlib.repo_tops, h._room_actions
old_mcp, old_lines = h._mcp, k._config_lines
helmlib.repo_tops = lambda: {"demo": [fb_repo]}
def feedback_text():
    return subprocess.check_output(G + ["-C", str(fb_origin), "show", fb_branch + ":docs/d.md"], text=True)
try:
    # Same Save as an answer: one commit, feedback never becomes an answer or a reopen.
    fb_handler, fbt, _ = h._serve_handler(fb_root, 43210, token="tk-fb")
    H = fb_handler
    count = int(subprocess.check_output(G + ["-C", str(fb_repo), "rev-list", "--count", fb_branch]))
    payload_fb = {"actions": [
        {"id": "fb-first", "kind": "feedback", "key": fb_key, "text": "Please explain the trade-off.\nA second line."},
        {"id": "fb-pick", "kind": "answer", "key": fb_key + "#D1", "hash": decs["D1"]["hash"], "text": "B"},
    ]}
    raw_fb = json.dumps(payload_fb).encode()
    code, body = call_http("POST", "/action", {"Origin": "http://127.0.0.1:43210", "X-Helm-Token": fbt, "Content-Length": str(len(raw_fb))}, raw_fb)
    assert code == 200, body
    txt = feedback_text()
    assert txt.count("## Open feedback") == 1 and "**Sam, " in txt and "A second line." in txt, txt
    assert k.parse(txt)[1][0]["answer"] == "B" and not k.parse(txt)[1][1]["answer"] and "Reopened" not in txt
    assert int(subprocess.check_output(G + ["-C", str(fb_repo), "rev-list", "--count", fb_branch])) == count + 1
    log = subprocess.check_output(G + ["-C", str(fb_repo), "log", "-1", "--format=%B", fb_branch], text=True)
    assert "Board-Event: fb-first" in log and "Board-Event: fb-pick" in log and "Saved-By: Sam" in log, log
    h.act_drain(root=fb_root)
    assert feedback_text() == txt   # event replay never appends twice
    # Held feedback is durable intake, and landing must wait for its commit.
    subprocess.run(G + ["-C", str(fb_repo), "checkout", "-q", fb_branch], check=True)
    before_held = (fb_repo / "docs/d.md").read_text()
    held_state = {"drained": {}, "receipts": {}}
    held_row = ({"id": "fb-held", "kind": "feedback", "key": fb_key, "text": "Before landing"}, True, "Sam", "demo", fb_branch, "docs/d.md", "feedback")
    h._drain_held_worktree(fb_repo, {"session": "holder"}, fb_key, [held_row], held_state, time.time())
    assert held_state["receipts"]["fb-held"]["state"] == "pending" and "fb-held" in held_state["drained"]
    assert (fb_repo / "docs/d.md").read_text() == before_held
    ask = h._ask_mod()
    pending = ask.pending_file(fb_repo)
    assert json.loads(pending.read_text())["kind"] == "feedback"
    assert k.landing(fb_repo) == 1
    # The same row twice is one intake, including after the page's pending receipt cleared its draft.
    ask.add_pending(fb_repo, "docs/d.md", "feedback", "Before landing", "Sam", event="fb-held", kind="feedback")
    assert len(pending.read_text().splitlines()) == 1
    # Apply under launchd's minimal environment, with only the fixture config and identity supplied.
    apply_env = {key: os.environ[key] for key in ("HOME", "PATH", "REGATTA_CONFIG", "GIT_CONFIG_GLOBAL")}
    apply_env["PATH"] = "/usr/bin:/bin"
    apply_env["PYTHONDONTWRITEBYTECODE"] = "1"
    apply_cmd = [sys.executable, str(Path(sys.argv[1]) / "ask"), "apply"]
    subprocess.run(apply_cmd + ["--no-commit"], cwd=fb_repo, env=apply_env, check=True)
    assert pending.exists() and k.landing(fb_repo) == 1
    # A failed commit keeps the row and rolls the file back, so the landing hold remains.
    hook = fb_repo / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o755)
    subprocess.run(apply_cmd, cwd=fb_repo, env=apply_env, check=True)
    assert pending.exists() and (fb_repo / "docs/d.md").read_text() == before_held
    assert k.landing(fb_repo) == 1
    hook.unlink()
    subprocess.run(apply_cmd, cwd=fb_repo, env=apply_env, check=True)
    applied = (fb_repo / "docs/d.md").read_text()
    assert applied.count("Before landing") == 1 and "**Sam, " in applied
    assert not pending.exists() and k.landing(fb_repo) == 0
    log = subprocess.check_output(G + ["-C", str(fb_repo), "log", "-1", "--format=%B"], text=True)
    assert "Board-Event: fb-held" in log
    # Replay after a successful local commit: no duplicate append even before a push.
    ask.add_pending(fb_repo, "docs/d.md", "feedback", "Before landing", "Sam", event="fb-held", kind="feedback")
    subprocess.run(apply_cmd, cwd=fb_repo, env=apply_env, check=True)
    assert (fb_repo / "docs/d.md").read_text() == applied
    subprocess.run(G + ["-C", str(fb_repo), "push", "-q", "origin", fb_branch], check=True)
    subprocess.run(G + ["-C", str(fb_repo), "checkout", "-q", "main"], check=True)
    # A room's claimed road cannot turn another viewer into the owner; listed short names can save.
    (fb_root / "overview-space.txt").write_text("space-feedback")
    k._config_lines = lambda key, *a, **kw: ["Sammy"] if key == k.OWNER_VIEWERS_KEY else old_lines(key, *a, **kw)
    fb_events = [
        {"seq": i + 1, "name": "helm-action", "from": {"name": who},
         "data": {"id": eid, "kind": "feedback", "key": key, "text": text, "road": "board (signed)"}}
        for i, (who, eid, key, text) in enumerate([
            ("Mallory", "fb-stranger", fb_key, "Never write this"),
            ("Sammy", "fb-room", fb_key, "More doc feedback"),
            ("Sammy", "fb-badpath", "demo@claude/test/feedback:../outside.md", "Invalid"),
            ("Sammy", "fb-itemkey", fb_key + "#D2", "Invalid"),
            ("Sammy", "fb-empty", fb_key, "  "),
        ])]
    os.environ["MEMO_SHEEP_MCP"] = "stub"
    # act_drain only reads a room when an MCP client exists.
    class FeedbackMcp:
        def call(self, name, args):
            if name == "live_events":
                after = args.get("after") or 0
                return {"events": [e for e in fb_events if e["seq"] > after], "next_after": max(after, len(fb_events))}
            return {}
    h._mcp = lambda *a: FeedbackMcp()
    rfb = h.act_drain(root=fb_root)["receipts"]
    assert rfb["fb-room"]["state"] == "pushed", rfb
    assert all(rfb[e]["state"] == "refused" for e in ("fb-stranger", "fb-badpath", "fb-itemkey", "fb-empty")), rfb
    txt2 = feedback_text()
    assert txt2.count("## Open feedback") == 1 and txt2.count("More doc feedback") == 1 and "Never write this" not in txt2
    assert txt2.index("Please explain") < txt2.index("More doc feedback")
    old_guarded = helmlib.guarded
    helmlib.guarded = lambda *a, **kw: True
    try:
        h.append_local_action({"id": "fb-guarded", "kind": "feedback", "key": fb_key, "text": "Private", "road": "board (signed)"}, fb_root)
        assert h.act_drain(root=fb_root)["receipts"]["fb-guarded"]["state"] == "refused"
        assert feedback_text() == txt2
    finally:
        helmlib.guarded = old_guarded
    # A second host with no receipt state dedupes from Board-Event on the branch itself.
    another = work / "cache-feedback-other"; another.mkdir()
    os.environ["HELM_ACTIONS_FILE"] = str(work / "other-actions.jsonl")
    h.append_local_action({"id": "fb-first", "kind": "feedback", "key": fb_key, "text": "Please explain the trade-off.\nA second line.", "road": "board (signed)"}, another)
    clone = work / "feedback-clone" / "demo"
    subprocess.run(G + ["clone", "-q", str(fb_origin), str(clone)], check=True)
    helmlib.repo_tops = lambda: {"demo": [clone]}
    h.act_drain(root=another)
    assert h.read_board_state(another)["receipts"]["fb-first"]["state"] == "pushed"
    assert feedback_text() == txt2
    expanded = h._expand_envelopes([({"id": "fb-save", "kind": "save", "doc": fb_key, "feedback": "Doc only"}, True, "Sam")])
    assert len(expanded) == 1 and expanded[0][0]["kind"] == "feedback" and expanded[0][0]["key"] == fb_key
    h.append_local_action({"id": "fb-save", "kind": "save", "doc": fb_key, "feedback": "Doc only", "road": "board (signed)"}, another)
    h.append_local_action(dict(expanded[0][0], road="board (signed)"), another)
    h.act_drain(root=another)
    assert feedback_text().count("Doc only") == 1
    # Only after intake was committed may the branch land and disappear; main contains the feedback.
    tip = subprocess.check_output(G + ["-C", str(fb_origin), "rev-parse", fb_branch], text=True).strip()
    subprocess.run(G + ["-C", str(fb_origin), "update-ref", "refs/heads/main", tip], check=True)
    subprocess.run(G + ["-C", str(fb_origin), "update-ref", "-d", "refs/heads/" + fb_branch], check=True)
    landed = subprocess.check_output(G + ["-C", str(fb_origin), "show", "main:docs/d.md"], text=True)
    assert landed.count("Before landing") == 1
finally:
    helmlib.repo_tops, h._room_actions = old_tops, old_room
    h._mcp, k._config_lines = old_mcp, old_lines
    os.environ.pop("MEMO_SHEEP_MCP", None)
print("PASS")
PY
python3 "$T/feedback.py" "$B" "$T/feedback" > "$T/feedback.out" 2>&1
check "$(tail -1 "$T/feedback.out")" "PASS" "doc feedback appends through Course merge in a branch commit, refuses other viewers and invalid keys, takes held feedback before landing and dedupes across clones"
if ! grep -q "^PASS$" "$T/feedback.out"; then cat "$T/feedback.out"; fi

echo "helm-board-ux S4: helm act --drain|--listen|--stats, POST /action (board, signed), Board-Event dedupe, room live_events/live_push, held worktree, Later ages/siblings, hail"
cat > "$T/s4_act.py" <<'PY'
import io, json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import asklib, helmlib, helm_render as h

work = Path(sys.argv[2]); work.mkdir(parents=True, exist_ok=True)
cli = [sys.executable, str(Path(sys.argv[1]).parent / "libexec/helm")]
# dispatch's queue, as ask's branch_run_going reads it: empty unless a case says a run is going (never this host's own)
def queue_stub(name, entries):
    q = work / name
    q.write_text("#!/usr/bin/env bash\nprintf '%%s\\n' %s\n" % json.dumps(json.dumps({"entries": entries, "unreadable": False, "why": [], "bad_stores": []})).replace("$", "\\$"))
    q.chmod(0o755)
    return str(q)
os.environ["ASK_DISPATCH_QUEUE"] = queue_stub("queue-empty", [])

G = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]

# 1. OWNER_ROUTES: board (signed) is an owner route; unsigned board is not
assert asklib.owner_source("Sam, board (signed)") and asklib.owner_source("Sam's board (signed)")
assert not asklib.owner_source("Sam, board") and not asklib.owner_source("Sam's board")
# said_by_owner (keel's taken_answer): the owner's routes, and an owner viewer's room answer as the held-worktree drain
# writes it, so the same answer counts alike on the commit road and the held road (the landing review's class A); the
# no-pick gate, relayed_by_owner, stays signed-only. owner_viewer is the drain's own rule (round 2): with
# keel/owner-viewers unset the owner's name only, never "every viewer", so a typed `<anyone>, board` line is no owner's
_own = asklib.owner()
room = "Relayed from %s (%s, board, 2026-11-22): A" % (_own, _own)
alex = "Relayed from Alex (Alex, board, 2026-11-22): A"
assert asklib.relayed_by_owner(room) is False and asklib.said_by_owner(room) is True
assert asklib.said_by_owner(alex) is False   # the key unset: another viewer is not the owner's
assert asklib.said_by_owner("Relayed from skipper (%s, board, 2026-11-22): A" % _own) is False   # the source names another
assert asklib.said_by_owner("Relayed from skipper (skipper, 2026-11-22): A") is False
assert asklib.said_by_owner("Relayed from Sam (Sam, board (signed), 2026-11-22): A") is True
assert asklib.said_by_owner("A — plain") is None
# owner_relay_line (relay-lost-on-curate): the owner's chat or GitHub pick in `ask answer`'s exact shape, nothing wider
assert asklib.owner_relay_line("Relayed from %s (%s, chat, 2026-12-16): C" % (_own, _own))
assert asklib.owner_relay_line("Relayed from %s (%s, GitHub, 2026-12-16): C" % (_own, _own))
assert asklib.owner_relay_line("Relayed from %s (%s's GitHub, 2026-12-16): C" % (_own, _own))   # ask's documented spelling
assert not asklib.owner_relay_line("Relayed from skipper (%s, chat, 2026-12-16): C" % _own)   # another who
assert not asklib.owner_relay_line("Relayed from %s (%s, form, 2026-12-16): C" % (_own, _own))   # another route
assert not asklib.owner_relay_line("Relayed from %s (%s, chat): C" % (_own, _own)) and not asklib.owner_relay_line("C")
assert asklib.typed_board_source("skipper, board") and asklib.typed_board_source("Sam , Board ") and not asklib.typed_board_source("Sam, board (signed)")
_cfg = Path(os.environ["REGATTA_CONFIG"]).resolve()
assert str(_cfg).startswith(str(work.resolve().parent)), _cfg   # the suite's own config dir, never a caller's
_ov = _cfg / "keel" / "owner-viewers"
_ov.parent.mkdir(parents=True, exist_ok=True)
_ov.write_text("Sammy\nSam (phone)\n")
try:
    assert asklib.said_by_owner("Relayed from Sammy (Sammy, board, 2026-11-22): A") is True
    phone = "Relayed from Sam (phone) (Sam (phone), board, 2026-11-22): A"   # a parenthesised viewer reads too
    assert asklib.board_room_who(phone) == "Sam (phone)" and asklib.said_by_owner(phone) is True
    assert asklib.said_by_owner(room) is (_own.casefold() in ("sammy", "sam (phone)"))   # listed names only, as keel reads
    assert asklib.said_by_owner(alex) is False
finally:
    _ov.unlink()
_k = h._keel()
assert _k.taken_answer(room) is False and _k.taken_answer(alex) is True
assert _k.taken_answer("Relayed from skipper (skipper, 2026-11-22): A") is True

# 2. Local server GET /overview/index.html injects helm-token only in HTTP response, never on disk; POST /action checks Origin and X-Helm-Token
root = h.cache_root(); (root / "overview").mkdir(parents=True, exist_ok=True)
disk_html = "<!doctype html><html><head><title>t</title></head><body>ok</body></html>"
(root / "overview" / "index.html").write_text(disk_html)
H, tok, _ = h._serve_handler(root, 43210, token="tk-s4")
# the server drains in a child (finish review, round 1: keel's gate is read afresh each pass); this suite's cases patch
# helmlib in this process, so they drain here, and the child road has its own case below
real_fresh = h.act_drain_fresh
h.act_drain_fresh = lambda root_p, timeout=900, verified=(): h.act_drain(root=root_p, verified=set(verified))   # the real one hands the POST's ids on (engine-room S5)
root_child = work / "cache-child"; root_child.mkdir(parents=True, exist_ok=True)
res_child = real_fresh(root_child)
assert isinstance(res_child, dict) and res_child.get("drained") == 0 and res_child.get("receipts") == {}, res_child

def call_http(method, path, headers=None, body=b""):
    req = H.__new__(H)
    req.path = path
    req.command = method
    req.headers = headers or {}
    req.rfile = io.BytesIO(body)
    req.wfile = io.BytesIO()
    status, resp_headers = [None], {}
    req.send_response = lambda code, *_: status.__setitem__(0, code)
    req.send_header = lambda k, v: resp_headers.__setitem__(k, v)
    req.end_headers = lambda: None
    if method == "GET":
        req.do_GET()
    else:
        req.do_POST()
    return status[0], req.wfile.getvalue().decode("utf-8")

code_get, html_get = call_http("GET", "/overview/index.html")
assert code_get == 200 and 'name="helm-token" id="helm-token" content="tk-s4"' in html_get
assert "helm-token" not in (root / "overview" / "index.html").read_text()
assert call_http("POST", "/action", {"Origin": "https://evil.example", "X-Helm-Token": tok}, b'{"id":"1","kind":"done"}')[0] == 403
assert call_http("POST", "/action", {"Origin": "http://127.0.0.1:43210", "X-Helm-Token": "wrong"}, b'{"id":"1","kind":"done"}')[0] == 403
# a non-ASCII token is a 403, never a dropped connection (compare_digest raises on a non-ASCII str: the landing review's S3)
assert call_http("POST", "/action", {"Origin": "http://127.0.0.1:43210"}, '{"id":"1","kind":"done","token":"\u00e9"}'.encode())[0] == 403

# 3. Git drainer on a scratch claude/* branch across two host clones
orig = work / "origin.git"
subprocess.run(G + ["init", "-q", "--bare", "-b", "main", str(orig)], check=True)
h1 = work / "host1" / "demo"; h2 = work / "host2" / "demo"
subprocess.run(G + ["init", "-q", "-b", "main", str(h1)], check=True)
subprocess.run(G + ["-C", str(h1), "remote", "add", "origin", str(orig)], check=True)
subprocess.run(G + ["-C", str(h1), "commit", "-q", "--allow-empty", "-m", "init"], check=True)
subprocess.run(G + ["-C", str(h1), "push", "-q", "-u", "origin", "main"], check=True)
branch = "claude/laptop/2026-11-02-s4"
subprocess.run(G + ["-C", str(h1), "checkout", "-q", "-b", branch], check=True)
(h1 / "docs").mkdir(parents=True, exist_ok=True)
doc_text = (
    "# S4 course\n\n## Decisions\n\n"
    "- **D1 — First pick?**\n  - A — fast\n  - B — safe\n\n  Reversible: yes\n\n  ➤ Recommended: A — fast\n\n  ➤ Answer:\n\n"
    "- **D2 — Second pick?**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: B — two\n\n  ➤ Answer:\n\n"
    "- **D3 — Third pick?**\n  - A — alpha\n  - B — beta\n\n  Reversible: yes\n\n  ➤ Recommended: A — alpha\n\n  ➤ Answer:\n"
)
(h1 / "docs" / "d.md").write_text(doc_text)
subprocess.run(G + ["-C", str(h1), "add", "-A"], check=True)
subprocess.run(G + ["-C", str(h1), "commit", "-q", "-m", "add doc"], check=True)
subprocess.run(G + ["-C", str(h1), "push", "-q", "-u", "origin", branch], check=True)
subprocess.run(G + ["-C", str(h1), "checkout", "-q", "main"], check=True)
subprocess.run(G + ["clone", "-q", str(orig), str(h2)], check=True)

k = h._keel()
_, decs = helmlib.doc_decisions(k, doc_text)
doc_key = "demo@%s:docs/d.md" % branch
helmlib.repo_tops = lambda: {"demo": [h1]}
# Seed asks.json with asked time (1 day before 1700000060) so --stats measures G3 median_days = 1.0
Path(os.environ["ASK_CACHE_DIR"]).mkdir(parents=True, exist_ok=True)
(Path(os.environ["ASK_CACHE_DIR"]) / "asks.json").write_text(json.dumps({"asks": [
    {"repo": "demo", "branch": branch, "rel": "docs/d.md", "item": "D1", "asked": 1700000060 - 86400, "hash": decs["D1"]["hash"]},
    {"repo": "demo", "branch": branch, "rel": "docs/d.md", "item": "D2", "asked": 1700000060 - 86400, "hash": decs["D2"]["hash"]},
]}))

# the landing review's round 2: a run of the branch still building on some host (dispatch's queue says running): the drain
# pushes nothing onto origin's tip, which would refuse that run's next push, and leaves the answer undrained for the pass
# after the run ends (ask's owner intake refuses the same: branch_run_going); a queue with no entry for it drains as before
os.environ["ASK_DISPATCH_QUEUE"] = queue_stub("queue-busy", [{"branch": branch, "repo": str(h1.resolve()), "state": "running", "running_on": "otherhost", "qid": "fleet:x"}])
prev_af = os.environ.get("HELM_ACTIONS_FILE")
os.environ["HELM_ACTIONS_FILE"] = str(work / "wait-actions.jsonl")
try:
    o_before = subprocess.check_output(G + ["-C", str(orig), "rev-parse", branch], text=True).strip()
    h.append_local_action({"v": 1, "id": "ev-wait", "kind": "answer", "key": doc_key + "#D1", "hash": decs["D1"]["hash"], "text": "A — fast", "road": "board (signed)"}, root)
    res_w = h.act_drain(root=root)
    assert "ev-wait" not in (res_w.get("receipts") or {}), res_w
    assert "ev-wait" not in (h.read_board_state(root).get("drained") or {})
    assert subprocess.check_output(G + ["-C", str(orig), "rev-parse", branch], text=True).strip() == o_before
finally:
    if prev_af is None:
        os.environ.pop("HELM_ACTIONS_FILE", None)
    else:
        os.environ["HELM_ACTIONS_FILE"] = prev_af
    cf = h.cache_actions_file(root)   # the case's answer leaves the cache log: D1 is the POST's below
    if cf.exists():
        cf.write_text("".join(l for l in cf.read_text().splitlines(True) if '"ev-wait"' not in l))
    os.environ["ASK_DISPATCH_QUEUE"] = queue_stub("queue-empty", [])

payload = json.dumps({"actions": [
    {"v": 1, "id": "ev-d1", "kind": "answer", "key": doc_key + "#D1", "hash": decs["D1"]["hash"], "text": "B — safe", "keys": 4, "took_ms": 2500, "corrections": 1, "at": 1700000060},
    {"v": 1, "id": "ev-d2", "kind": "take", "key": doc_key + "#D2", "hash": decs["D2"]["hash"], "text": "= recommended", "keys": 1, "took_ms": 900, "corrections": 0, "at": 1700000060},
]}).encode("utf-8")
code_post, body_post = call_http("POST", "/action", {"Origin": "http://127.0.0.1:43210", "X-Helm-Token": tok, "Content-Length": str(len(payload))}, payload)
res_post = json.loads(body_post)
assert code_post == 200 and res_post["ok"] is True, res_post
rcpts = res_post["receipts"]
assert rcpts["ev-d1"]["state"] == "pushed" and rcpts["ev-d2"]["state"] == "pushed" and rcpts[doc_key]["state"] == "pushed", rcpts
# this landing's review: the POST's answer holds the public receipts only, as the page and live_push do: a guarded
# repo's earlier refusal stays on this host
bs_g = h.read_board_state(root)
bs_g["receipts"]["ev-guarded-old"] = {"id": "ev-guarded-old", "kind": "answer", "key": "hushrepo@claude/x:docs/d.md#D1",
                                      "status": "refused", "state": "refused", "why": "guarded: answer where the doc is", "at": time.time()}
h.write_board_state(bs_g, root)
real_g = helmlib.guarded
helmlib.guarded = lambda r, **kw: Path(str(r)).name == "hushrepo"
try:
    pay_g = json.dumps({"v": 1, "id": "ev-post-g", "kind": "bringback", "key": "pr:https://example.invalid/pr/77", "hash": "h77", "at": int(time.time())}).encode("utf-8")
    code_g, body_g = call_http("POST", "/action", {"Origin": "http://127.0.0.1:43210", "X-Helm-Token": tok, "Content-Length": str(len(pay_g))}, pay_g)
    rc_g = json.loads(body_g)["receipts"]
    assert code_g == 200 and "ev-post-g" in rc_g and "ev-guarded-old" not in rc_g and "hushrepo" not in body_g, body_g
finally:
    helmlib.guarded = real_g
log_msg = subprocess.check_output(["git", "-C", str(orig), "log", "-1", "--format=%B", branch], text=True)
assert "Saved-By: Sam" in log_msg and "Taken-By: helm act --drain (the board)" in log_msg and "Saved-Items" not in log_msg, log_msg
assert "Board-Event: ev-d1" in log_msg and "Board-Event: ev-d2" in log_msg, log_msg
assert subprocess.check_output(["git", "-C", str(orig), "rev-list", "--count", "%s~1..%s" % (branch, branch)], text=True).strip() == "1"
# keel's lookout reads it as the owner's answer, so it wakes the run waiting on D1 and D2 (never "the lookout's own Save")
assert k.saved_items(log_msg) is None and k.not_owners_answer(log_msg, {}, ["D1", "D2"], []) is None and not k.plumbed_by_other(log_msg)

# Second host drains the same event IDs: deduped via Board-Event on origin, no second commit
commits_before = subprocess.check_output(["git", "-C", str(orig), "rev-list", "--count", branch], text=True).strip()
root2 = work / "cache2"; root2.mkdir(parents=True, exist_ok=True)
helmlib.repo_tops = lambda: {"demo": [h2]}
os.environ["HELM_ACTIONS_FILE"] = str(work / "host2-state" / "actions.jsonl")   # the second host's own state, as a real one's
try:
    h.append_local_action({"v": 1, "id": "ev-d1", "kind": "answer", "key": doc_key + "#D1", "hash": decs["D1"]["hash"], "text": "B — safe", "road": "board (signed)"}, root2)
    res_h2 = h.act_drain(root=root2)
finally:
    os.environ.pop("HELM_ACTIONS_FILE", None)
commits_after = subprocess.check_output(["git", "-C", str(orig), "rev-list", "--count", branch], text=True).strip()
assert commits_before == commits_after and res_h2["receipts"]["ev-d1"]["state"] == "pushed", (commits_before, commits_after, res_h2)

# Host with no clone of the repo drains nothing and leaves the event undrained
root_noclone = work / "cache-noclone"; root_noclone.mkdir(parents=True, exist_ok=True)
h.append_local_action({"v": 1, "id": "ev-noclone", "kind": "answer", "key": "missing@claude/x/y:docs/d.md#D1", "hash": "h", "text": "A"}, root_noclone)
res_nc = h.act_drain(root=root_noclone)
assert "ev-noclone" not in h.read_board_state(root_noclone).get("drained", {}) and "ev-noclone" not in res_nc["receipts"]

# Refusals: changed item hash, already answered item, path traversal, non-claude branch, diverged branch
helmlib.repo_tops = lambda: {"demo": [h1]}
for eid, key, hval, txt in (
    ("ev-badhash", doc_key + "#D3", "stale-hash", "A"),
    ("ev-already", doc_key + "#D1", decs["D1"]["hash"], "A"),
    ("ev-trav", "demo@%s:../../outside.md#D1" % branch, "h", "A"),
    ("ev-main", "demo@main:docs/d.md#D1", "h", "A"),
):
    h.append_local_action({"v": 1, "id": eid, "kind": "answer", "key": key, "hash": hval, "text": txt, "road": "board (signed)"}, root)
res_ref = h.act_drain(root=root)["receipts"]
assert res_ref["ev-badhash"]["state"] == "refused" and res_ref["ev-badhash"]["why"] == "changed — look again", res_ref["ev-badhash"]
# the item's answer is a bare value: the doc's last commit may be another item's, so no name is guessed from it (the
# landing review's S3, pick A); a `Relayed from` answer still names its giver
assert res_ref["ev-already"]["state"] == "refused" and res_ref["ev-already"]["why"] == "answered already", res_ref["ev-already"]
assert h._answered_by(None, None, None, {"answer": "Relayed from skipper (skipper, 2026-11-22): A"}) == "skipper"
assert res_ref["ev-trav"]["state"] == "refused" and res_ref["ev-main"]["state"] == "refused"
# a doc named with a space, a `+` or a non-ASCII letter is a doc: its key reads, and a drain never refuses it as an
# invalid key, which board.js takes as final and so deletes the draft (the landing review's round 2, its S3, pick A);
# a `..` segment and a leading `/` are still refused
for rel in ("docs/my plan-2026-11-20.md", "docs/plan+v2-2026-11-20.md", "docs/über-plan-2026-11-20.md"):
    m = h.ACTION_KEY_RE.match("demo@%s:%s#D1" % (branch, rel))
    assert m and m.group(3) == rel, rel
for bad in ("demo@%s:docs/a#b.md#D1" % branch, "demo@%s:docs/a\nb.md#D1" % branch):
    assert not h.ACTION_KEY_RE.match(bad), bad
for eid, rel in (("ev-spaced", "docs/my plan-2026-11-20.md"), ("ev-root", "/etc/passwd")):
    h.append_local_action({"v": 1, "id": eid, "kind": "answer", "key": "demo@%s:%s#D1" % (branch, rel), "hash": "h", "text": "A", "road": "board (signed)"}, root)
res_sp = h.act_drain(root=root)["receipts"]
assert not res_sp.get("ev-spaced", {}).get("why", "").startswith("invalid key"), res_sp.get("ev-spaced")
assert res_sp["ev-root"]["state"] == "refused" and res_sp["ev-root"]["why"].startswith("invalid key"), res_sp["ev-root"]

# Diverged branch: the answer goes onto origin's tip, this host's branch left as it is (the owner, 2026-12-13: answers
# refused "diverged" never reached the doc). A local commit origin lacks, beside origin's own: neither holds the other
side = subprocess.check_output(G + ["-C", str(h1), "commit-tree", "main^{tree}", "-p", "main", "-m", "local only"], text=True).strip()
subprocess.run(G + ["-C", str(h1), "branch", "-f", branch, side], check=True)
o_before = subprocess.check_output(G + ["-C", str(orig), "rev-parse", branch], text=True).strip()
h.append_local_action({"v": 1, "id": "ev-div", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A", "road": "board (signed)"}, root)
res_div = h.act_drain(root=root)["receipts"]
assert res_div["ev-div"]["state"] == "pushed", res_div["ev-div"]
assert res_div["ev-div"].get("text") == "A", res_div["ev-div"]   # the words ride on the receipt: every browser's card shows them
o_after = subprocess.check_output(G + ["-C", str(orig), "rev-parse", branch], text=True).strip()
assert subprocess.run(G + ["-C", str(orig), "merge-base", "--is-ancestor", o_before, o_after]).returncode == 0 and o_after != o_before
assert "Board-Event: ev-div" in subprocess.check_output(G + ["-C", str(orig), "log", "-1", "--format=%B", branch], text=True)
assert "D3" in subprocess.check_output(G + ["-C", str(orig), "show", "%s:docs/d.md" % branch], text=True)
assert subprocess.check_output(G + ["-C", str(h1), "rev-parse", branch], text=True).strip() == side   # never moved here
# the cases below answer D3 again: origin and this host go back to before this one
subprocess.run(G + ["-C", str(orig), "update-ref", "refs/heads/" + branch, o_before], check=True)
subprocess.run(G + ["-C", str(h1), "update-ref", "refs/remotes/origin/" + branch, o_before], check=True)
subprocess.run(G + ["-C", str(h1), "branch", "-f", branch, o_before], check=True)
# an answer an older drain refused "diverged" is taken again, once: its drained mark goes, its receipt says so
bs = {"receipts": {"ev-old": {"id": "ev-old", "state": "refused", "status": "refused", "why": h.DIVERGED_WHY, "at": 1},
                   "ev-gone": {"id": "ev-gone", "state": "refused", "status": "refused", "why": "answered already", "at": 1}},
      "drained": {"ev-old": 1, "ev-gone": 1}}
assert h.requeue_diverged(bs) == ["ev-old"] and "ev-old" not in bs["drained"] and "ev-gone" in bs["drained"], bs
assert bs["receipts"]["ev-old"]["state"] == "sent" and bs["receipts"]["ev-old"]["requeued"] is True
bs["receipts"]["ev-old"].update(state="refused", status="refused", why=h.DIVERGED_WHY); bs["drained"]["ev-old"] = 2
assert h.requeue_diverged(bs) == [] and bs["drained"]["ev-old"] == 2   # once: a second refusal is never looped
# issue [requeue-diverged-gone]: a drain takes a requeued answer again only where it finds its envelope. One in the log
# is drained again (here refused for its stale hash, never the diverged why); one in neither the log nor a room (this
# host reads none) is refused for good with an answer-again why, never left `sent` until RECEIPT_DAYS
st_rq, t_rq = h.read_board_state(root), time.time() - 60
for eid in ("ev-rq-here", "ev-rq-gone"):
    st_rq["receipts"][eid] = {"id": eid, "kind": "answer", "key": doc_key + "#D3", "state": "refused", "status": "refused",
                              "why": h.DIVERGED_WHY, "at": t_rq}
    st_rq["drained"][eid] = t_rq
h.write_board_state(st_rq, root)
h.append_local_action({"v": 1, "id": "ev-rq-here", "kind": "answer", "key": doc_key + "#D3", "hash": "0" * 16, "text": "A", "road": "board (signed)"}, root)
res_rq = h.act_drain(root=root)["receipts"]
assert res_rq["ev-rq-gone"]["state"] == "refused" and res_rq["ev-rq-gone"]["why"] == h.REQUEUE_GONE_WHY, res_rq["ev-rq-gone"]
assert res_rq["ev-rq-here"]["state"] == "refused" and res_rq["ev-rq-here"]["why"] not in (h.DIVERGED_WHY, h.REQUEUE_GONE_WHY), res_rq["ev-rq-here"]
assert "ev-rq-gone" in h.read_board_state(root)["drained"]   # never read again
# the review loop: a requeued answer whose one copy here is the log's room-road line (the room event itself may be gone)
# is taken again from that line, never refused as gone; a room-road line of an answer nobody requeued stays skipped
st_rc = h.read_board_state(root)
st_rc["receipts"]["ev-rq-roomcopy"] = {"id": "ev-rq-roomcopy", "kind": "answer", "key": doc_key + "#D3", "state": "refused",
                                       "status": "refused", "why": h.DIVERGED_WHY, "at": t_rq}
st_rc["drained"]["ev-rq-roomcopy"] = t_rq
h.write_board_state(st_rc, root)
h.append_local_action({"v": 1, "id": "ev-rq-roomcopy", "kind": "answer", "key": doc_key + "#D3", "hash": "0" * 16, "text": "A",
                       "road": "room", "drained_at": t_rq}, root)
h.append_local_action({"v": 1, "id": "ev-roomcopy-plain", "kind": "answer", "key": doc_key + "#D3", "hash": "0" * 16, "text": "A",
                       "road": "room", "drained_at": t_rq}, root)
res_rc = h.act_drain(root=root)["receipts"]
assert res_rc["ev-rq-roomcopy"]["state"] == "refused" and res_rc["ev-rq-roomcopy"]["why"] not in (h.DIVERGED_WHY, h.REQUEUE_GONE_WHY) \
    and "is not" not in res_rc["ev-rq-roomcopy"]["why"], res_rc["ev-rq-roomcopy"]
assert "ev-roomcopy-plain" not in res_rc, res_rc.get("ev-roomcopy-plain")
# …and a pass that could not read the room puts one it requeued back as it was, for a pass that can
bs_rq = {"receipts": {"ev-rq": {"id": "ev-rq", "state": "refused", "status": "refused", "why": h.DIVERGED_WHY, "at": 1}}, "drained": {"ev-rq": 1}}
was_rq = {}
assert h.requeue_diverged(bs_rq, was_rq) == ["ev-rq"]
assert h.settle_requeued(bs_rq, set(), False, was_rq, 5) == [] and bs_rq["receipts"]["ev-rq"].get("why") == h.DIVERGED_WHY \
    and not bs_rq["receipts"]["ev-rq"].get("requeued") and bs_rq["drained"]["ev-rq"] == 1, bs_rq
assert h.requeue_diverged(bs_rq, was_rq) == ["ev-rq"] and h.settle_requeued(bs_rq, {"ev-rq"}, True, was_rq, 5) == [] \
    and bs_rq["receipts"]["ev-rq"]["state"] == "sent", bs_rq   # found: taken again

# 4. Held worktree on this host writes ask answer's pending row instead of committing
wt_held = work / "wt-held"
subprocess.run(G + ["-C", str(h1), "worktree", "add", "-q", str(wt_held), branch], check=True)
real_holder = k.holder
k.holder = lambda wt, me=False: {"session": "s-held-1234"} if Path(wt).resolve() == wt_held.resolve() else None
held_hail_log = work / "held-hail.jsonl"
held_hail = work / "held-hail-stub.py"
# the stand-in refuses what hail's parse_about refuses (AGENTS.md: a stub that takes any argument hides the refusal), and
# records the sender hail would read
held_hail.write_text("""#!/usr/bin/env python3
import json, os, re, sys
a = sys.argv[1:]
if "--about" in a and not re.match(r"^([^:\\s]+):([^:\\s]+):([^#\\s]+)(?:#(D\\d+))?$", a[a.index("--about") + 1]):
    sys.exit("hail: --about is REPO:BRANCH:DOC[#Dn]")
open(%r, "a").write(json.dumps(a + ["sender=" + os.environ.get("CLAUDE_CODE_SESSION_ID", "")]) + "\\n")
print(json.dumps({"verdict": "delivered", "road": "socket"}))
""" % str(held_hail_log))
held_hail.chmod(0o755)
os.environ["HELM_HAIL"] = str(held_hail)
try:
    h.append_local_action({"v": 1, "id": "ev-pend", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "B — beta", "road": "board (signed)"}, root)
    res_pend = h.act_drain(root=root)["receipts"]
    assert res_pend["ev-pend"]["state"] == "pending" and "session s-held-1" in res_pend["ev-pend"]["why"], res_pend["ev-pend"]
    # this landing's review: the answer wakes its run, as `ask answer`'s held road does: the holder is hailed once, with a
    # pointer and never the answer's words
    assert res_pend["ev-pend"].get("detail") == "hailed: delivered via socket", res_pend["ev-pend"]
    hh = [json.loads(l) for l in held_hail_log.read_text().splitlines()]
    assert len(hh) == 1 and hh[0][0] == "s-held-1234" and hh[0][hh[0].index("--about") + 1] == "demo:%s:docs/d.md#D3" % branch, hh
    assert "beta" not in held_hail_log.read_text(), hh
    # a doc whose name holds a space: hail's --about would exit, so the hail goes as a pointer in its text; and the hail
    # never names the session that started `helm open` as its sender (the landing review's S3s)
    assert h._hail_about("demo", branch, "docs/my plan.md", "D1") == [] and h._hail_about("demo", branch, "docs/../x.md", "D1") == []
    assert h._hail_about("demo", branch, "docs/d.md", "D1") == ["--about", "demo:%s:docs/d.md#D1" % branch]
    os.environ["CLAUDE_CODE_SESSION_ID"] = "s-opener-1"
    try:
        assert h._hail_holder({"session": "s-held-1234"}, "demo", branch, "docs/my plan.md", "D1") == "hailed: delivered via socket"
    finally:
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    last = json.loads(held_hail_log.read_text().splitlines()[-1])
    assert "--about" not in last and "docs/my plan.md#D1" in last[last.index("--text") + 1] and last[-1] == "sender=", last
    held_hail_log.write_text(held_hail_log.read_text().splitlines()[0] + "\n")
    # The newest envelope in a new batch is chosen before intake; neither may replace an already accepted pending answer.
    h.append_local_action({"v": 1, "id": "ev-pend-unsigned", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A — alpha", "at": 1700000200}, root)
    h.append_local_action({"v": 1, "id": "ev-pend-older", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "C — older", "at": "soon"}, root)
    res_pend = h.act_drain(root=root)["receipts"]
    assert res_pend["ev-pend-unsigned"]["state"] == "refused" and "answered already" in res_pend["ev-pend-unsigned"]["why"], res_pend["ev-pend-unsigned"]
    assert res_pend["ev-pend-older"]["state"] == "refused" and res_pend["ev-pend-older"]["why"].startswith("superseded"), res_pend["ev-pend-older"]
    pfile = h._ask_mod().pending_file(wt_held)
    prows = [json.loads(line) for line in pfile.read_text().splitlines() if line.strip()]
    assert any(r.get("item") == "D3" and "B — beta" in r.get("line", "") and asklib.relayed_by_owner(r.get("line", "")) is True for r in prows), prows
    assert not any(r.get("item") == "D3" and "A — alpha" in r.get("line", "") for r in prows), prows
    assert not any("C — older" in r.get("line", "") for r in prows), prows
    # Accepted pending answers carry their reservation through apply, independently of later envelope timestamps.
    assert all(r.get("first") for r in prows if r.get("item") == "D3"), prows
    # this landing's review (pick A): a worktree a /finish is landing (its `finishing` marker) takes no feedback row, as
    # G4 read the intake already and the landing's ExitWorktree removes it; the Save waits undrained, with no receipt
    fin = k.tree_git_dir(wt_held) / "claude" / "finishing"
    fin.parent.mkdir(parents=True, exist_ok=True)
    fin.touch()
    try:
        h.append_local_action({"v": 1, "id": "fb-landing", "kind": "feedback", "key": doc_key, "text": "After G4", "road": "board (signed)"}, root)
        res_fin = h.act_drain(root=root)["receipts"]
        assert "fb-landing" not in res_fin, res_fin.get("fb-landing")
        assert "After G4" not in pfile.read_text(), pfile.read_text()
    finally:
        fin.unlink()
    res_fin = h.act_drain(root=root)["receipts"]
    assert res_fin["fb-landing"]["state"] == "pending", res_fin["fb-landing"]
    assert "After G4" in pfile.read_text(), pfile.read_text()
    # the finish review's pick A: a /finish that touches its marker after the drain's first check, before the append,
    # still holds the Save undrained (add_pending judges the marker again under the intake lock)
    real_ask_mod = h._ask_mod
    am = real_ask_mod()
    real_add = am.add_pending
    def racing(*a, **kw):
        fin.touch()
        return real_add(*a, **kw)
    am.add_pending = racing
    h._ask_mod = lambda: am
    try:
        h.append_local_action({"v": 1, "id": "fb-race", "kind": "feedback", "key": doc_key, "text": "Raced G4", "road": "board (signed)"}, root)
        res_race = h.act_drain(root=root)["receipts"]
        assert "fb-race" not in res_race, res_race.get("fb-race")
        assert "Raced G4" not in pfile.read_text(), pfile.read_text()
    finally:
        h._ask_mod = real_ask_mod
        fin.unlink()
    res_race = h.act_drain(root=root)["receipts"]
    assert res_race["fb-race"]["state"] == "pending", res_race["fb-race"]
    # finish review, round 2: an item another host's drain answered on origin, the held worktree still behind it, is
    # answered already, as the plumb road judges it (ask apply would drop a pending row for it)
    behind = subprocess.check_output(G + ["-C", str(orig), "log", "--format=%H", "--grep=add doc", branch], text=True).split()[0]
    subprocess.run(G + ["-C", str(wt_held), "reset", "-q", "--hard", behind], check=True)
    h.append_local_action({"v": 1, "id": "ev-held-orig", "kind": "answer", "key": doc_key + "#D1", "hash": decs["D1"]["hash"], "text": "A — fast", "road": "board (signed)"}, root)
    res_ho = h.act_drain(root=root)["receipts"]
    assert res_ho["ev-held-orig"]["state"] == "refused" and res_ho["ev-held-orig"]["why"].startswith("answered already"), res_ho["ev-held-orig"]
    subprocess.run(G + ["-C", str(wt_held), "reset", "-q", "--hard", "refs/remotes/origin/" + branch], check=True)
    # finish review, round 3: a held worktree ahead of origin that re-asked D1 (its answer cleared, not yet pushed) takes
    # the board's answer; origin's older copy is no judgement
    (wt_held / "docs" / "d.md").write_text(doc_text)
    subprocess.run(G + ["-C", str(wt_held), "commit", "-q", "-am", "re-ask D1"], check=True)
    h.append_local_action({"v": 1, "id": "ev-held-ahead", "kind": "answer", "key": doc_key + "#D1", "hash": decs["D1"]["hash"], "text": "B — safe", "road": "board (signed)"}, root)
    res_ha = h.act_drain(root=root)["receipts"]
    assert res_ha["ev-held-ahead"]["state"] == "pending", res_ha["ev-held-ahead"]
    subprocess.run(G + ["-C", str(wt_held), "reset", "-q", "--hard", "refs/remotes/origin/" + branch], check=True)
    # keel-approve-split S4 review: a detached mid-rebase worktree (rebase-merge/head-name == refs/heads/<branch>)
    # leaves board saves undrained, held or not, and refuses only one that waited RECEIPT_DAYS; a stopped `git am`, its
    # branch still checked out, is a held worktree as any other
    (h1 / "rebase-conflict.txt").write_text("main\n")
    subprocess.run(G + ["-C", str(h1), "add", "rebase-conflict.txt"], check=True)
    subprocess.run(G + ["-C", str(h1), "commit", "-q", "-m", "main conflict"], check=True)
    (wt_held / "rebase-conflict.txt").write_text("branch\n")
    subprocess.run(G + ["-C", str(wt_held), "add", "rebase-conflict.txt"], check=True)
    subprocess.run(G + ["-C", str(wt_held), "commit", "-q", "-m", "branch conflict"], check=True)
    subprocess.run(G + ["-C", str(wt_held), "rebase", "main"], capture_output=True, text=True)
    assert k.git_busy(wt_held) == "rebase-merge" and k._branch_wt(h1, branch) == wt_held
    rb_rows = [
        ({"v": 1, "id": "ev-rb-ans", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"],
          "text": "A — alpha", "road": "board (signed)"}, True, "Sam", "demo", branch, rel, "D3"),
        ({"v": 1, "id": "ev-rb-fb", "kind": "feedback", "key": doc_key,
          "text": "during rebase", "road": "board (signed)"}, True, "Sam", "demo", branch, rel, ""),
    ]
    real_ask_rb = h._ask_mod
    am_rb = real_ask_rb()
    real_going = am_rb.branch_run_going
    try:
        # 1. Held mid-rebase (with finishing marker, as /finish leaves it): waits undrained
        fin.touch()
        rb_state = {"drained": {}, "receipts": {}}
        h._drain_doc_saves(doc_key, rb_rows, rb_state, time.time())
        assert rb_state["drained"] == {} and rb_state["receipts"] == {}, rb_state
        fin.unlink()
        # 2. Unheld mid-rebase with truthy branch_run_going: waits undrained
        k.holder = lambda wt, me=True: None
        am_rb.branch_run_going = lambda top_, br_: "its run is running on a host"
        h._ask_mod = lambda: am_rb
        rb_state2 = {"drained": {}, "receipts": {}}
        h._drain_doc_saves(doc_key, rb_rows, rb_state2, time.time())
        assert rb_state2["drained"] == {} and rb_state2["receipts"] == {}, rb_state2
        # 3. Unheld mid-rebase, no run going: waits undrained too, the branch ref unmoved; an aged row alone is refused
        am_rb.branch_run_going = lambda top_, br_: None
        rb_before = subprocess.check_output(G + ["-C", str(h1), "rev-parse", "refs/heads/" + branch], text=True).strip()
        rb_state3 = {"drained": {}, "receipts": {}}
        rb_now = time.time()
        rb_aged = (dict(rb_rows[1][0], id="ev-rb-old", at=int(rb_now) - (h.RECEIPT_DAYS + 1) * 86400),) + rb_rows[1][1:]
        rb_young = (dict(rb_rows[0][0], at=int(rb_now) - 86400),) + rb_rows[0][1:]
        h._drain_doc_saves(doc_key, [rb_young, rb_aged], rb_state3, rb_now)
        assert set(rb_state3["drained"]) == {"ev-rb-old"} and "ev-rb-ans" not in rb_state3["receipts"], rb_state3
        assert rb_state3["receipts"]["ev-rb-old"]["state"] == "refused" and "unfinished rebase in %s" % wt_held in rb_state3["receipts"]["ev-rb-old"]["why"], rb_state3
        assert subprocess.check_output(G + ["-C", str(h1), "rev-parse", "refs/heads/" + branch], text=True).strip() == rb_before
    finally:
        if fin.exists():
            fin.unlink()
        am_rb.branch_run_going = real_going
        h._ask_mod = real_ask_rb
        k.holder = lambda wt, me=True: {"session": "sess-held-9999", "age": 30} if Path(wt).resolve() == wt_held.resolve() else None
        subprocess.run(G + ["-C", str(wt_held), "rebase", "--abort"], check=True)
        subprocess.run(G + ["-C", str(wt_held), "reset", "-q", "--hard", "refs/remotes/origin/" + branch], check=True)
        subprocess.run(G + ["-C", str(h1), "reset", "-q", "--hard", "HEAD~1"], check=True)
    # 4. Held, a `git am` stopped (rebase-apply there, HEAD on the branch): the session is told, as in any held worktree
    am_dir = k.tree_git_dir(wt_held) / "rebase-apply"
    am_dir.mkdir()
    real_held = h._drain_held_worktree
    am_told = []
    h._drain_held_worktree = lambda wt_, hinfo_, *a: am_told.append((Path(wt_).resolve(), hinfo_["session"]))
    try:
        assert k.git_busy(wt_held) == "rebase-apply"
        h._drain_doc_saves(doc_key, rb_rows, {"drained": {}, "receipts": {}}, time.time())
        assert am_told == [(wt_held.resolve(), "sess-held-9999")], am_told
    finally:
        h._drain_held_worktree = real_held
        am_dir.rmdir()
finally:
    k.holder = real_holder
    os.environ.pop("HELM_HAIL", None)
    subprocess.run(G + ["-C", str(h1), "worktree", "remove", "--force", str(wt_held)], check=True)

# 5. Room road (live_events + live_push via stub MEMO_SHEEP_MCP): cannot carry board (signed), checks from.name, pushes receipt
mcp_log = work / "mcp-pushes.jsonl"
# an HTTP stand-in for spacesheep's MCP server, as keel's suites run one (keel's Mcp posts JSON-RPC over HTTP)
import http.server, threading
class McpStub(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        m, rid = req.get("method"), req.get("id")
        if rid is None:
            self.send_response(202); self.send_header("Content-Length", "0"); self.end_headers(); return
        res = {"protocolVersion": "2025-06-18", "capabilities": {}}
        if m == "tools/call":
            name, args = req["params"].get("name"), req["params"].get("arguments") or {}
            if name == "live_events":
                after = args.get("after") or 0
                all_evs = [
                    {"seq": 1, "name": "helm-action", "from": {"name": "Mallory"}, "data": {"v": 1, "id": "ev-mallory", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A"}},
                    {"seq": 2, "name": "helm-action", "from": {"name": "Sam"}, "data": {"v": 1, "id": "ev-room-d3", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A — alpha", "road": "board (signed)", "signed": True, "keys": 2, "took_ms": 1100, "corrections": 0, "at": 1700000120}},
                    # the owner under a short room name keel/owner-viewers lists (the S4 fix round's review, item 16)
                    {"seq": 3, "name": "helm-action", "from": {"name": "Sammy"}, "data": {"v": 1, "id": "ev-room-short", "kind": "bringback", "key": "pr:https://example.invalid/pr/9", "hash": "h9", "at": 1700000130}},
                    # S5's second landing review: a room hold drained hours late is refused, never replayed onto a released PR
                    {"seq": 4, "name": "helm-action", "from": {"name": "Sam"}, "data": {"v": 1, "id": "ev-room-hold-old", "kind": "hold", "key": "pr:https://github.com/o/demo/pull/7", "slug": "o/demo", "pr": 7, "at": 1700000140}},
                    # how long the owner had the board on screen (board_seen.py): no action, a row in the owner's time
                    {"seq": 5, "name": "helm-seen", "at": time.time() - 5, "from": {"name": "Sam"}, "data": {"v": 1, "spells": [[int(time.time()) - 600, int(time.time()) - 300]]}},
                ]
                out = {"events": [e for e in all_evs if e["seq"] > after], "next_after": max(after, len(all_evs))}
            elif name == "live_push":
                with open(mcp_log, "a") as f:
                    f.write(json.dumps(args) + "\n")
                out = {"ok": True}
            else:
                out = {}
            res = {"content": [{"type": "text", "text": json.dumps(out)}]}
        body = json.dumps({"jsonrpc": "2.0", "id": rid, "result": res}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
mcp_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), McpStub)
threading.Thread(target=mcp_srv.serve_forever, daemon=True).start()
(root / "overview-space.txt").write_text("space-uuid-s4\n")
os.environ["MEMO_SHEEP_MCP"] = "http://127.0.0.1:%d/mcp" % mcp_srv.server_address[1]
os.environ["SPACESHEEP_KEY"] = "ss_live_test"
seen_dir = root / "owner-time"
os.environ["OWNER_TIME_DIR"] = str(seen_dir)
real_lines = k._config_lines
k._config_lines = lambda key, *a, **kw: ["Sammy"] if key == k.OWNER_VIEWERS_KEY else real_lines(key, *a, **kw)
try:
    res_room = h.act_drain(root=root)["receipts"]
    assert res_room["ev-mallory"]["state"] == "refused" and "is not Sam" in res_room["ev-mallory"]["why"], res_room["ev-mallory"]
    assert res_room["ev-room-short"]["state"] == "drained", res_room["ev-room-short"]
    assert res_room["ev-room-hold-old"]["state"] == "refused" and "press hold again" in res_room["ev-room-hold-old"]["why"], res_room["ev-room-hold-old"]
    assert res_room["ev-room-d3"]["state"] == "pushed", res_room["ev-room-d3"]
    room_log = subprocess.check_output(["git", "-C", str(orig), "log", "-1", "--format=%B", branch], text=True)
    assert "Saved-By: Sam" in room_log and "Board-Event: ev-room-d3" in room_log, room_log
    spells = [json.loads(l) for f in seen_dir.glob("board-*.jsonl") for l in f.read_text().splitlines()]
    assert [round(x["end"] - x["start"]) for x in spells] == [300], spells   # the same pass read the owner's time of the board
    # the room event asked for `board (signed)`: the drainer kept it as the room's, never the signed road's
    kept = [json.loads(l) for l in h.state_actions_file().read_text().splitlines() if l.strip()]
    assert [(x.get("road"), "kept_at" in x, "drained_at" in x) for x in kept if x.get("id") == "ev-room-d3"] == [("room", True, False), ("room", False, True)] and not any(x.get("signed") for x in kept if x.get("id") == "ev-room-d3"), kept
    pushes = [json.loads(l) for l in mcp_log.read_text().splitlines() if l.strip()]
    assert len(pushes) >= 1 and pushes[-1]["edits"][0]["anchor"] == "helm-receipt" and "ev-room-d3" in pushes[-1]["edits"][0]["html"], pushes
    # CLI --listen --once
    r_listen = subprocess.run(cli + ["act", "--listen", "--once"], capture_output=True, text=True, timeout=15)
    assert r_listen.returncode == 0, r_listen.stderr
finally:
    k._config_lines = real_lines
    os.environ.pop("MEMO_SHEEP_MCP", None)
    os.environ.pop("SPACESHEEP_KEY", None)
# the review loop: a pass that cannot read its room (here a board space but no MCP) puts a requeued answer back as it
# was, and says nothing of it: no drained count, no line, so no state write or anchor push every poll
assert os.environ.get("PLAN_NO_DEPLOY") and (root / "overview-space.txt").exists()
st_un = h.read_board_state(root)
st_un["receipts"]["ev-rq-unread"] = {"id": "ev-rq-unread", "kind": "answer", "key": doc_key + "#D3", "state": "refused",
                                     "status": "refused", "why": h.DIVERGED_WHY, "at": time.time() - 60}
st_un["drained"]["ev-rq-unread"] = time.time() - 60
h.write_board_state(st_un, root)
r_un = h.act_drain(root=root)
assert r_un["drained"] == 0 and not any("ev-rq-unread" in l for l in r_un["lines"]), (r_un["drained"], r_un["lines"])
assert r_un["receipts"]["ev-rq-unread"]["why"] == h.DIVERGED_WHY and not r_un["receipts"]["ev-rq-unread"].get("requeued")
# …and the room counts as read to its end only on an empty page in the known shape: a reply with no `events` list, or
# events with no seq past the cursor, leave it unread (an event missing then is not gone)
class RoomStub:
    def __init__(self, pages):
        self.pages = list(pages)
    def call(self, name, args):
        return self.pages.pop(0) if self.pages else {"events": []}
for pages, whole in (([{"ok": True}], False), ([{"events": [{"name": "x", "seq": None}]}], False),
                     ([{"events": [{"name": "x", "seq": 1}]}, {"events": []}], True), ([{"events": []}], True)):
    st_r = {}
    h._room_actions(RoomStub(pages), "space-x", status=st_r)
    assert bool(st_r.get("complete")) is whole, (pages, st_r)

# a room event's time: the room's own (seconds, milliseconds, ISO), else the envelope's, else 0 (old to every bound)
assert h._room_time(1700000000, {}) == 1700000000.0 and h._room_time(1700000000000, {}) == 1700000000.0
assert h._room_time("2023-11-14T22:13:20Z", {}) == 1700000000.0 and h._room_time(None, {"at": 1700000005}) == 1700000005.0
assert h._room_time("not a time", {}) == 0.0 and h._room_time(True, {}) == 0.0

# 5b. S5: a board land and hold. Only the local road with a passkey's assertion reaches autofinish-run --by board, which
# verifies it (wharf-runs' board_cases.py); the room never lands, and the token road alone lands nothing
now_l = int(time.time())
LAND = {"v": 1, "kind": "land", "key": "pr:https://github.com/o/demo/pull/7", "repo": "demo", "slug": "o/demo",
        "branch": "claude/x/2026-11-24-land", "pr": 7, "head": "a" * 40, "at": now_l,
        "assertion": {"id": "credOwner1", "authenticatorData": "x", "clientDataJSON": "y", "signature": "z"}}
bl = {"receipts": {}, "drained": {}, "later": []}
h._drain_land(dict(LAND, id="ev-land-room"), bl, now_l, False)
assert bl["receipts"]["ev-land-room"]["state"] == "refused" and "room event never lands" in bl["receipts"]["ev-land-room"]["why"], bl
h._drain_land(dict(LAND, id="ev-land-tok", assertion=None), bl, now_l, True)
assert "token alone lands nothing" in bl["receipts"]["ev-land-tok"]["why"], bl
h._drain_land(dict(LAND, id="ev-land-nowt"), bl, now_l, True)
assert "no worktree of claude/x/2026-11-24-land" in bl["receipts"]["ev-land-nowt"]["why"], bl
afr_log = work / "afr-board.log"
afr = work / "afr-board"
afr.write_text("#!/usr/bin/env python3\nimport json, sys\nf = sys.argv[sys.argv.index('--signed') + 1]\n"
               "open(%r, 'a').write(json.dumps({'argv': sys.argv[1:4], 'signed': json.load(open(f))}) + '\\n')\n"
               "print('refused: x — signed for another land (the PR, its head or the repo moved since the touch): press land again' if 'refuse' in sys.argv[1] else 'landed: #7 x at aaaaaaaa — merged')\n"
               "sys.exit(3 if 'refuse' in sys.argv[1] else 1 if 'crash' in sys.argv[1] else 0)\n" % str(afr_log))
afr.chmod(0o755)
real_peer, real_bwt = h.helmlib.peer, h._branch_worktree
h.helmlib.peer = lambda name: str(afr) if name == "autofinish-run" else real_peer(name)
try:
    h._branch_worktree = lambda repo, branch: "/wt/ok"
    h.append_local_action(dict(LAND, id="ev-land-ok", road="board (signed)"), root)
    res_land = h.act_drain(root=root)["receipts"]
    assert res_land["ev-land-ok"]["state"] == "landed" and "landed: #7" in res_land["ev-land-ok"]["detail"], res_land["ev-land-ok"]
    got = [json.loads(l) for l in afr_log.read_text().splitlines()]
    assert got[-1]["argv"] == ["/wt/ok", "--by", "board"] and got[-1]["signed"]["yes"] == {"id": "ev-land-ok", "at": now_l}, got
    assert got[-1]["signed"]["assertion"]["id"] == "credOwner1" and got[-1]["signed"]["road"] == "board (signed)", got
    h._branch_worktree = lambda repo, branch: "/wt/refuse"
    h.append_local_action(dict(LAND, id="ev-land-no", road="board (signed)"), root)
    res_land = h.act_drain(root=root)["receipts"]
    assert res_land["ev-land-no"]["state"] == "refused" and res_land["ev-land-no"]["why"].startswith("signed for another land"), res_land["ev-land-no"]
    # any exit but autofinish-run's refusal (3) or usage (2) may follow a merge: never read as refused (the landing's review)
    h._branch_worktree = lambda repo, branch: "/wt/crash"
    h.append_local_action(dict(LAND, id="ev-land-crash", road="board (signed)"), root)
    res_land = h.act_drain(root=root)["receipts"]
    assert res_land["ev-land-crash"]["state"] == "unclear" and "could not tell whether it landed (exit 1" in res_land["ev-land-crash"]["why"], res_land["ev-land-crash"]
finally:
    h.helmlib.peer, h._branch_worktree = real_peer, real_bwt
# hold: the PR labelled `hold` through the core's api, from either road; a hold that names no PR is refused
hold_calls, cc, saved = [], h.helmlib._common(), {}
saved.update(api=cc.api, tk=getattr(cc, "token"), edit=cc.edit_pr)
pr_body = {"b": "Report."}
cc.api = lambda m, path, body=None, tok=None, **k: (hold_calls.append((m, path, body)) or (200, {"body": pr_body["b"]} if m == "GET" else {}))
setattr(cc, "token", lambda: "tok")
cc.edit_pr = lambda slug, n, tok=None, **f: (hold_calls.append(("EDIT", n, f.get("body"))) or {"number": n})
try:
    h._drain_hold(dict(LAND, id="ev-hold-ok", kind="hold"), bl, now_l, False)
    assert bl["receipts"]["ev-hold-ok"]["state"] == "held" and ("POST", "/repos/o/demo/issues/7/labels", {"labels": ["hold"]}) in hold_calls, (bl, hold_calls)
    assert not [x for x in hold_calls if x[0] == "EDIT"], hold_calls   # a body with no tool's note is left as it is
    # build CI held it first: its note in the body makes the label the tool's, which `pr ready` would take off
    pr_body["b"] = "Report.\n\n" + cc.CI_HOLD_NOTE
    h._drain_hold(dict(LAND, id="ev-hold-ci", kind="hold"), bl, now_l, True)
    assert bl["receipts"]["ev-hold-ci"]["state"] == "held" and ("EDIT", 7, "Report.") in hold_calls, (bl["receipts"]["ev-hold-ci"], hold_calls)
    cc.edit_pr = lambda slug, n, tok=None, **f: None
    h._drain_hold(dict(LAND, id="ev-hold-stuck", kind="hold"), bl, now_l, True)
    assert "would take the label off" in bl["receipts"]["ev-hold-stuck"]["why"], bl["receipts"]["ev-hold-stuck"]
    h._drain_hold(dict(LAND, id="ev-hold-bad", kind="hold", slug="", pr=None), bl, now_l, True)
    assert "no repo slug or PR number" in bl["receipts"]["ev-hold-bad"]["why"], bl
finally:
    cc.api, cc.edit_pr = saved["api"], saved["edit"]
    setattr(cc, "token", saved["tk"])
# a nested repo's held card (`group/demo`) finds its worktree among the checkouts named `demo` whose path ends in it
real_tops = h.helmlib.repo_tops
nest = work / "nest" / "group" / "demo"
subprocess.run(G + ["init", "-q", "-b", "main", str(nest)], check=True)
subprocess.run(G + ["-C", str(nest), "commit", "-q", "--allow-empty", "-m", "base"], check=True)
subprocess.run(G + ["-C", str(nest), "worktree", "add", "-q", "-b", "claude/x/2026-11-24-nest", str(work / "nest-wt")], check=True)
h.helmlib.repo_tops = lambda *a, **k: {"demo": [work / "elsewhere" / "demo", nest]}
try:
    got_wt = h._branch_worktree("group/demo", "claude/x/2026-11-24-nest")
    assert got_wt and Path(got_wt).resolve() == (work / "nest-wt").resolve(), got_wt
    assert h._branch_worktree("other/demo", "claude/x/2026-11-24-nest") is None
finally:
    h.helmlib.repo_tops = real_tops
# the server: /enrol, the pinned keys' ids beside the token, and the default browser for a page that cannot sign
code_en, html_en = call_http("GET", "/enrol")
assert code_en == 200 and "navigator.credentials.create" in html_en and "regatta/board-keys" in html_en, html_en[:200]
real_pinned = h._board_pinned
h._board_pinned = lambda: (["credOwner1", "credOwner2"], "")   # the page reads the pinned keys once, through _board_pinned
try:
    code_get, html_get = call_http("GET", "/overview/index.html")
    assert 'name="helm-board-keys" id="helm-board-keys" content="credOwner1,credOwner2"' in html_get, html_get[:400]
    assert "helm-board-keys-why" not in html_get, html_get[:400]
finally:
    h._board_pinned = real_pinned
opened = []
import webbrowser
real_open = webbrowser.open
webbrowser.open = lambda u, *a, **k: opened.append(u) or True
try:
    def okh(b):
        return {"Origin": "http://localhost:43210", "X-Helm-Token": tok, "Content-Length": str(len(b))}
    b_ok = b'{"path": "/overview/index.html?land=pr%3Ahttps%3A%2F%2Fgithub.com%2Fo%2Fdemo%2Fpull%2F7"}'
    assert call_http("POST", "/browser", okh(b_ok), b_ok)[0] == 200
    assert opened == ["http://localhost:43210/overview/index.html?land=pr%3Ahttps%3A%2F%2Fgithub.com%2Fo%2Fdemo%2Fpull%2F7"], opened
    for b_bad in (b'{"path": "https://evil.example/"}', b'{"path": "/../x/index.html"}', b'{"path": "//evil.example/index.html"}'):
        assert call_http("POST", "/browser", okh(b_bad), b_bad)[0] == 400, b_bad
    assert call_http("POST", "/browser", {"Origin": "http://localhost:43210", "X-Helm-Token": "wrong"}, b'{"path": "/overview/index.html"}')[0] == 403
    assert call_http("POST", "/browser", {"Origin": "https://evil.example", "X-Helm-Token": tok}, b'{"path": "/overview/index.html"}')[0] == 403
    assert len(opened) == 1, opened
finally:
    webbrowser.open = real_open
# a card's land facts: the slug and number from its URL, GitHub's head; none on a draft or a row without a head
assert h.land_facts({"url": "https://github.com/o/demo/pull/7", "headRefOid": "b" * 40}) == {"slug": "o/demo", "pr": 7, "head": "b" * 40}
assert h.land_facts({"url": "https://github.com/o/demo/pull/7", "headRefOid": "b" * 40, "isDraft": True}) == {}
assert h.land_facts({"url": "https://github.com/o/demo/pull/7"}) == {} and h.land_facts(None) == {}
# S5's landing review: with the card's checkout, Land only where a worktree here stands at the PR's very head
_wt = str(work / "lf")
subprocess.run(G + ["init", "-q", "-b", "main", _wt], check=True)
subprocess.run(G + ["-C", _wt, "commit", "-q", "--allow-empty", "-m", "a"], check=True)
subprocess.run(G + ["-C", _wt, "branch", "claude/x/lf"], check=True)
subprocess.run(G + ["-C", _wt, "worktree", "add", "-q", _wt + "-w", "claude/x/lf"], check=True, capture_output=True)
_tip = subprocess.run(["git", "-C", _wt, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
_row = {"url": "https://github.com/o/demo/pull/7", "headRefOid": _tip, "headRefName": "claude/x/lf"}
assert h.land_facts(_row, _wt, {}) == {"slug": "o/demo", "pr": 7, "head": _tip}
assert h.land_facts(dict(_row, title="WIP: demo"), _wt, {}) == {"slug": "o/demo", "pr": 7}, "a WIP: PR no pr ready curated: Hold, never Land"
# a land started only where it ends inside the drain child's own bound (act_drain_fresh's HELM_LAND_BY)
_lb = os.environ.pop(h.LAND_BY_ENV, None)
try:
    assert h._land_fits(), "no bound named: it fits"
    os.environ[h.LAND_BY_ENV] = "%.0f" % (time.time() + h.LAND_TIMEOUT + 60)
    assert h._land_fits(), "a whole land's time left: it fits"
    os.environ[h.LAND_BY_ENV] = "%.0f" % (time.time() + h.LAND_TIMEOUT - 60)
    assert not h._land_fits(), "less than a land's time left: left for the next pass"
    _st = {"drained": {}, "receipts": {}}
    _env = {"id": "land-fits", "key": "pr:x", "repo": "demo", "branch": "claude/x/lf", "assertion": {}}
    _bw, _peer = h._branch_worktree, h.helmlib.peer
    h._branch_worktree, h.helmlib.peer = (lambda repo, branch: _wt), (lambda name: "/nonexistent/autofinish-run")
    try:
        assert h._drain_land(_env, _st, time.time(), True) is False and _st == {"drained": {}, "receipts": {}}, \
            "a land that would not fit: undrained, no receipt, nothing run"
    finally:
        h._branch_worktree, h.helmlib.peer = _bw, _peer
finally:
    os.environ.pop(h.LAND_BY_ENV, None)
    if _lb is not None:
        os.environ[h.LAND_BY_ENV] = _lb
assert h.land_facts(dict(_row, headRefOid="c" * 40), _wt, {}) == {"slug": "o/demo", "pr": 7}, "a cached row older than a push offers no land (Hold's facts stay)"
assert h.land_facts(dict(_row, headRefName="claude/x/elsewhere"), _wt, {}) == {"slug": "o/demo", "pr": 7}, "a branch with no worktree here: Hold, never Land"
# the primary checkout is no worktree a land runs from (autofinish-run refuses it), in land_facts and in the drain's finder
subprocess.run(G + ["-C", _wt, "checkout", "-q", "-b", "claude/x/prim"], check=True)
assert h.land_facts(dict(_row, headRefName="claude/x/prim"), _wt, {}) == {"slug": "o/demo", "pr": 7}, "the primary checkout offers no Land"
assert "claude/x/prim" not in h._worktree_heads(_wt) and h._worktree_heads(_wt).get("claude/x/lf") == _tip
_rt = h.helmlib.repo_tops
h.helmlib.repo_tops = lambda: {"lfdemo": [Path(_wt)]}
try:
    assert h._branch_worktree("lfdemo", "claude/x/prim") is None
    assert Path(h._branch_worktree("lfdemo", "claude/x/lf") or "/nowhere").resolve() == Path(_wt + "-w").resolve()   # a Mac's /private spelling
finally:
    h.helmlib.repo_tops = _rt
# with no key pinned, the page carries boardsign's reason beside the empty ids
_why = h._board_pinned
h._board_pinned = lambda: ([], "regatta/board-keys in the config dir differs from the overlay's committed line")
try:
    assert h.board_key_ids() == [] and "differs" in h.board_keys_why()
finally:
    h._board_pinned = _why
_memo = {}
h.land_facts(_row, _wt, _memo)
assert list(_memo) == [_wt], _memo
# the default-browser road takes the characters encodeURIComponent leaves bare
assert h.BROWSER_PATH_RE.fullmatch("/overview/index.html?land=pr%3Ahttps%3A%2F%2Fgithub.com%2Fo%2Fr%2Fpull%2F5%7C%235%20Fix%20(x)!*'")
assert not h.BROWSER_PATH_RE.fullmatch("/overview/index.html?land=a b")
# localhost may resolve to ::1: a port another process holds there is taken, and the board's serve refuses it
import socket as _so
# a port free on both families: 127.0.0.1's first, then ::1 held on that number, so serve's own v4 bind never meets
# another process's port (the landing review: an ephemeral ::1 port could be in use on 127.0.0.1)
_v6 = None
for _try in range(10):
    _v4 = _so.socket(_so.AF_INET)
    try:
        _v4.bind(("127.0.0.1", 0)); _p6 = _v4.getsockname()[1]
    finally:
        _v4.close()
    try:
        _v6 = _so.socket(_so.AF_INET6)
        _v6.setsockopt(_so.IPPROTO_IPV6, _so.IPV6_V6ONLY, 1)
        _v6.bind(("::1", _p6)); _v6.listen()
        break
    except OSError:
        _v6.close(); _v6 = None
if _v6 is not None:
    assert h._v6_taken(_p6) is True
    assert h.serve(str(root), _p6, idle=1) == 1, "a squatted [::1] port: no board"
    _v6.close()
    assert h._v6_taken(_p6) is False

# 6. snooze, done, bringback, and S2's two finish review items (aged-out poll row; sibling |title and ~N keys)
h.append_local_action({"v": 1, "id": "ev-snz", "kind": "snooze", "key": "pr:https://example.invalid/pr/1", "hash": "h-pr1", "title": "PR 1", "at": int(time.time())}, root)
h.append_local_action({"v": 1, "id": "ev-done", "kind": "done", "key": "task:p1/Review", "hash": "h-rev", "title": "Review", "at": int(time.time())}, root)
h.act_drain(root=root)
lat = h.read_later()
assert {x["key"]: x["kind"] for x in lat} == {"pr:https://example.invalid/pr/1": "snooze", "task:p1/Review": "done"}, lat
# Sibling with the same base key comes and goes: key_cards gives two like cards `|title`, then `~2` (S2's finish review)
own = h.board_columns()[0]
c_dup1 = h._card("task", "Review", own, plan_id="p1", hash="h-rev")
c_dup2 = h._card("task", "Review", own, plan_id="p1", hash="h-other")
h.key_cards([c_dup1, c_dup2])
assert (c_dup1["key"], c_dup2["key"]) == ("task:p1/Review|Review", "task:p1/Review|Review~2"), (c_dup1["key"], c_dup2["key"])
# snoozed under its sibling-time key, it is still held once the sibling leaves and its key is the bare one (_base_key + hash)
h.append_local_action({"v": 1, "id": "ev-sib", "kind": "snooze", "key": "task:p1/Review|Review~2", "hash": "h-other", "title": "Review", "at": int(time.time())}, root)
h.act_drain(root=root)
c_lone = h._card("task", "Review", own, plan_id="p1", hash="h-other")
h.key_cards([c_lone])
assert c_lone["key"] == "task:p1/Review"
q_sib, lat_sib = h.decide_queue([c_lone], h.read_later())
assert not q_sib["groups"] and [(x["key"], x["kind"]) for x in lat_sib] == [("task:p1/Review", "snooze")], (q_sib, lat_sib)
# Bringback removes from Later
h.append_local_action({"v": 1, "id": "ev-bb", "kind": "bringback", "key": "pr:https://example.invalid/pr/1", "at": int(time.time())}, root)
h.act_drain(root=root)
assert "pr:https://example.invalid/pr/1" not in {x["key"] for x in h.read_later()}
# this landing's review: an older snooze and a newer bring-back drained in one pass apply in their own times' order, not
# their roads' (local first): the card is back
h.append_local_action({"v": 1, "id": "ev-ord-bb", "kind": "bringback", "key": "pr:https://example.invalid/pr/5", "hash": "h5", "at": int(time.time())}, root)
h.append_local_action({"v": 1, "id": "ev-ord-snz", "kind": "snooze", "key": "pr:https://example.invalid/pr/5", "hash": "h5", "title": "PR 5", "at": int(time.time()) - 60}, root)
h.act_drain(root=root)
assert "pr:https://example.invalid/pr/5" not in {x["key"] for x in h.read_later()}, h.read_later()
# S6's landing review, round 2: a row main wrote (a `c` card digest) under a sibling-time key is cleared by Bring back,
# which sends the card's `k` digest under its bare key
h.append_local_action({"v": 1, "id": "ev-old-c", "kind": "done", "key": "pr:https://example.invalid/pr/8~2", "hash": "c0123456789abcde", "title": "PR 8", "at": int(time.time()) - 30}, root)
h.act_drain(root=root)
assert "pr:https://example.invalid/pr/8~2" in {x["key"] for x in h.read_later()}, h.read_later()
h.append_local_action({"v": 1, "id": "ev-old-bb", "kind": "bringback", "key": "pr:https://example.invalid/pr/8", "hash": "k0123456789abcde", "at": int(time.time())}, root)
h.act_drain(root=root)
assert not any(x["key"].startswith("pr:https://example.invalid/pr/8") for x in h.read_later()), h.read_later()
# finish review, round 3: two like siblings (same base key and hash) are held each by its own press, never one for the other
t1 = h._card("task", "Twin", own, plan_id="p2", hash="h-twin")
t2 = h._card("task", "Twin", own, plan_id="p2", hash="h-twin")
h.key_cards([t1, t2])
h.append_local_action({"v": 1, "id": "ev-twin2", "kind": "done", "key": t2["key"], "hash": "h-twin", "title": "Twin", "at": int(time.time())}, root)
h.act_drain(root=root)
_, lat_t = h.decide_queue([t1, t2], h.read_later())
assert [x["key"] for x in lat_t] == [t2["key"]], lat_t
h.append_local_action({"v": 1, "id": "ev-twin1", "kind": "done", "key": t1["key"], "hash": "h-twin", "title": "Twin", "at": int(time.time())}, root)
h.act_drain(root=root)
_, lat_t = h.decide_queue([t1, t2], h.read_later())
assert sorted(x["key"] for x in lat_t) == sorted([t1["key"], t2["key"]]), lat_t

# S2 finish review item 1: when a ship's ask card ages out of asks.json (ASK_POLL_DAYS), plan_view/plan_cards/absorb_polled keep its key and item hash so Later still holds it
doc_aged = work / "aged.md"
doc_aged.write_text("# Aged\n\n## Decisions\n\n- **D1 — Still open?**\n  - A — yes\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
_, aged_decs = helmlib.doc_decisions(k, doc_aged.read_text())
aged_hash = aged_decs["D1"]["hash"]
st_ship = {"id": "ship-aged", "topic": "Aged ship", "tasks": [{
    "id": "t1", "title": "S1", "status": "waiting", "repo": str(h1), "branch": "claude/aged",
    "doc": str(doc_aged), "blockers": ["open ask docs/aged.md#D1"], "parked": [],
    "asks": [{"open": True, "ref": "docs/aged.md#D1", "doc": str(doc_aged), "summary": "Still open?", "mode": "ask"}]
}], "totals": {}}
pv = h.plan_view(st_ship)
pc = h.plan_cards(pv)
merged_aged = h.absorb_polled(pc, [])   # empty poll_cards: poll row aged out
h.key_cards([c for c in merged_aged if c["column"] == own])
ask_aged = [c for c in merged_aged if c["kind"] == "ask"][0]
assert ask_aged["key"] == "demo@claude/aged:docs/aged.md#D1" and ask_aged["hash"] == aged_hash, ask_aged
h.append_local_action({"v": 1, "id": "ev-aged-snz", "kind": "snooze", "key": ask_aged["key"], "hash": aged_hash, "at": int(time.time())}, root)
h.act_drain(root=root)
q_aged, lat_aged = h.decide_queue([ask_aged], h.read_later())
assert len(q_aged["docs"]) == 1 and q_aged["docs"][0]["open"] == 0 and q_aged["docs"][0]["items"] == [ask_aged["key"]] and any(x["key"] == ask_aged["key"] for x in lat_aged), (q_aged, lat_aged)

# 7. hail runs wharf-runs' hail with a pointer, never the answer's words. The stub refuses what the real hail refuses
# (AGENTS.md: a stub that takes any argument hides the tool's refusal): --about only as REPO:BRANCH:DOC[#Dn], a ref first,
# one --text, and it answers --json with its record as hail does
hail_log = work / "hail.log"
hail_stub = work / "hail_stub.py"
hail_stub.write_text("""#!/usr/bin/env python3
import json, re, sys
a, i, ref = {}, 1, None
while i < len(sys.argv):
    x = sys.argv[i]
    if x in ("--json", "--dry-run"):
        a[x] = True
    elif x in ("--text", "--kind", "--about", "--when") and i + 1 < len(sys.argv):
        a[x] = sys.argv[i + 1]; i += 1
    elif not x.startswith("-") and ref is None:
        ref = x
    else:
        sys.exit("hail: unexpected %%r" %% x)
    i += 1
if not ref or not a.get("--text"):
    sys.exit("hail: usage")
if "--about" in a and not re.match(r"^([^:\\s]+):([^:\\s]+):([^#\\s]+)(?:#(D\\d+))?$", a["--about"]):
    sys.exit("hail: --about is REPO:BRANCH:DOC[#Dn] (got %%r)" %% a["--about"])
open(%r, "a").write(json.dumps([ref, a]) + "\\n")
rec = {"road": "socket", "verdict": "delivered", "target": ref}
print(json.dumps(rec) if a.get("--json") else "delivered")
""" % str(hail_log))
hail_stub.chmod(0o755)
os.environ["HELM_HAIL"] = str(hail_stub)
try:
    h.append_local_action({"v": 1, "id": "ev-hail", "kind": "hail", "key": doc_key + "#D1", "session": "run-123", "text": "CONFIDENTIAL_ANSWER_TEXT", "at": int(time.time()), "road": "board (signed)"}, root)
    h.append_local_action({"v": 1, "id": "ev-hail-pr", "kind": "hail", "key": "pr:https://example.invalid/pr/1", "run": "run-456", "at": int(time.time()), "road": "board (signed)"}, root)
    h.append_local_action({"v": 1, "id": "ev-hail-none", "kind": "hail", "key": "pr:https://example.invalid/pr/2", "at": int(time.time()), "road": "board (signed)"}, root)
    res_hail = h.act_drain(root=root)["receipts"]
    assert res_hail["ev-hail"]["state"] == "delivered" and res_hail["ev-hail-pr"]["state"] == "delivered", (res_hail["ev-hail"], res_hail["ev-hail-pr"])
    assert res_hail["ev-hail-none"]["state"] == "refused", res_hail["ev-hail-none"]
    # finish review, round 2: an id led by '-' would reach hail's argv as an option: refused, never hailed
    h.append_local_action({"v": 1, "id": "ev-hail-dash", "kind": "hail", "key": "pr:https://example.invalid/pr/4", "session": "--kind", "at": int(time.time()), "road": "board (signed)"}, root)
    assert h.act_drain(root=root)["receipts"]["ev-hail-dash"]["state"] == "refused"
    calls = [json.loads(l) for l in hail_log.read_text().splitlines()]
    assert calls[0][0] == "run-123" and calls[0][1]["--about"] == "demo:%s:docs/d.md#D1" % branch and calls[0][1]["--json"], calls
    assert calls[1][0] == "run-456" and "--about" not in calls[1][1] and "pr:https://example.invalid/pr/1" in calls[1][1]["--text"], calls
    assert "CONFIDENTIAL_ANSWER_TEXT" not in hail_log.read_text() and len(calls) == 2, calls
    # the cache purged (board-state.json gone): the drained ids kept beside the action log keep every hail from going
    # again (the fix round's review, item 14)
    (root / "board-state.json").unlink()
    h.act_drain(root=root)
    assert len(hail_log.read_text().splitlines()) == 2, hail_log.read_text()
finally:
    os.environ.pop("HELM_HAIL", None)

# 7b. one doc that will not read (a D-id twice) is refused; the hail beside it is sent once and the snooze drains
dup = work / "dup"; subprocess.run(G + ["clone", "-q", str(orig), str(dup)], check=True)
subprocess.run(G + ["-C", str(dup), "checkout", "-q", branch], check=True)
(dup / "docs" / "dup.md").write_text(doc_text + "\n- **D1 — Again?**\n  - A — x\n\n  ➤ Answer:\n")
subprocess.run(G + ["-C", str(dup), "add", "-A"], check=True)
subprocess.run(G + ["-C", str(dup), "commit", "-q", "-m", "a doc with D1 twice"], check=True)
subprocess.run(G + ["-C", str(dup), "push", "-q", "origin", branch], check=True)
os.environ["HELM_HAIL"] = str(hail_stub)
try:
    h.append_local_action({"v": 1, "id": "ev-dup", "kind": "answer", "key": "demo@%s:docs/dup.md#D2" % branch, "hash": "h", "text": "A", "road": "board (signed)"}, root)
    h.append_local_action({"v": 1, "id": "ev-hail-2", "kind": "hail", "key": "pr:https://example.invalid/pr/3", "run": "run-789", "road": "board (signed)"}, root)
    h.append_local_action({"v": 1, "id": "ev-snz-2", "kind": "snooze", "key": "pr:https://example.invalid/pr/3", "hash": "h-pr3", "road": "board (signed)"}, root)
    r1 = h.act_drain(root=root)["receipts"]; h.act_drain(root=root)
    assert r1["ev-dup"]["state"] == "refused" and "the drain failed" in r1["ev-dup"]["why"], r1["ev-dup"]
    assert r1["ev-snz-2"]["state"] == "drained" and r1["ev-hail-2"]["state"] == "delivered", (r1["ev-snz-2"], r1["ev-hail-2"])
    assert sum(1 for l in hail_log.read_text().splitlines() if "run-789" in l) == 1, hail_log.read_text()
finally:
    os.environ.pop("HELM_HAIL", None)

# 7b'. two answers to one item in one drain: the newer is committed, the older said superseded (round 2's review)
(dup / "docs" / "two.md").write_text("# Two\n\n## Decisions\n\n- **D1 — Pick?**\n  - A — a\n  - B — b\n\n  Reversible: yes\n\n  ➤ Recommended: A — a\n\n  ➤ Answer:\n")
subprocess.run(G + ["-C", str(dup), "add", "-A"], check=True)
subprocess.run(G + ["-C", str(dup), "commit", "-q", "-m", "two"], check=True)
subprocess.run(G + ["-C", str(dup), "push", "-q", "origin", branch], check=True)
_, two = helmlib.doc_decisions(k, (dup / "docs" / "two.md").read_text())
two_key = "demo@%s:docs/two.md#D1" % branch
h.append_local_action({"v": 1, "id": "ev-new", "kind": "answer", "key": two_key, "hash": two["D1"]["hash"], "text": "B", "at": 200, "road": "board (signed)"}, root)
h.append_local_action({"v": 1, "id": "ev-old", "kind": "answer", "key": two_key, "hash": two["D1"]["hash"], "text": "A", "at": 100, "road": "board (signed)"}, root)
r2 = h.act_drain(root=root)["receipts"]
assert r2["ev-new"]["state"] == "pushed" and r2["ev-old"]["state"] == "refused" and "superseded" in r2["ev-old"]["why"], (r2["ev-new"], r2["ev-old"])
two_text = subprocess.check_output(["git", "-C", str(orig), "show", "%s:docs/two.md" % branch], text=True)
assert "➤ Answer:\n  B" in two_text or "Answer: B" in two_text or "\n  B\n" in two_text, two_text

# 7c. the ask poll's drain (a deadline) leaves the pass to a drain already running instead of waiting on it
import fcntl
holder_f = open(root / "act.lock", "w"); fcntl.flock(holder_f, fcntl.LOCK_EX)
t0 = time.time(); busy = h.act_drain(root=root, deadline=time.time() + 1)
holder_f.close()
assert time.time() - t0 < 5 and busy["lines"] and busy["lines"][0].startswith("busy"), (time.time() - t0, busy)

# 7d. a receipt's why leaves this host with no path, URL or remote in it
assert h.scrub("claude/x: uncommitted changes in /tmp/a/wt — its session takes the Saves") == "claude/x: uncommitted changes in … — its session takes the Saves"
assert h.scrub("To https://github.com/o/r.git ! [rejected]") == "To … ! [rejected]" and h.scrub("D1 is not in docs/d.md") == "D1 is not in docs/d.md"

# 7e. the S4 fix round (D5-A)
# a snooze's, done's or hail's receipt names a card's key, never repo@…: one of a repo guarded since stays here, as an
# answer's does; a guarded repo's name anywhere in the key or the why counts (`.git` read off)
real_g, real_u, real_t = helmlib.guarded, helmlib.guard_unread, helmlib.repo_tops
helmlib.guard_unread = lambda *a, **k: False
helmlib.repo_tops = lambda: {"hushrepo": [work / "hushrepo"], "demo": [work / "demo"]}
helmlib.guarded = lambda r, **k: Path(str(r)).name in ("hushrepo", "peeronly")
pub = h.public_receipts({
    "e1": {"id": "e1", "kind": "snooze", "key": "pr:https://github.com/o/hushrepo/pull/3", "state": "drained"},
    "e2": {"id": "e2", "kind": "hail", "key": "run:hushrepo/abc", "state": "delivered"},
    "e3": {"id": "e3", "kind": "done", "key": "pr:https://github.com/o/demo/pull/4", "state": "drained"},
    "e4": {"id": "e4", "kind": "answer", "key": "hushrepo@claude/x:docs/a.md#D1", "state": "pushed"},
    "e5": {"id": "e5", "kind": "hail", "key": "run:demo/abc", "state": "refused", "why": "hail failed: hushrepo.git is gone"},
    "e6": {"id": "e6", "kind": "snooze", "key": "run:demo/hushrepository", "state": "drained"},
    "e7": {"id": "e7", "kind": "done", "key": "run:peeronly/abc123", "state": "drained"},   # guarded, cloned on the peer alone
})
assert sorted(pub) == ["e3", "e6"], pub
# the owner's words on a receipt stay here where they name a hidden or guarded repo, whole or as a part, at a sentence's
# end or inside a longer hyphenated word (the landing review's rounds 1-3); the receipt itself still goes
helmlib.repo_tops = lambda: {"hushrepo": [work / "hushrepo"], "hush-two": [work / "hush-two"], "demo": [work / "demo"]}
helmlib.guarded = lambda r, **k: Path(str(r)).name in ("hushrepo", "peeronly", "hush-two", "peer-only")
texts = ["B, keep hushrepo.", "B - leave hush-two.", "B - the hush-two-side job", "B - leave peer-only.", "B - keep the hushrepos",
         "B, with tests"]   # peer-only: guarded, cloned on no host here (the landing review's round 4)
said = {"t%d" % i: {"id": "t%d" % i, "kind": "answer", "key": "demo@claude/x:docs/a.md#D%d" % i, "state": "pushed", "text": t}
        for i, t in enumerate(texts)}
pub = h.public_receipts(said)
assert sorted(pub) == ["t%d" % i for i in range(6)] and [("text" in pub["t%d" % i]) for i in range(6)] == [False] * 5 + [True], pub
# the board's listener switch (helm/listen): off, or no core, starts none; absent, it starts as before
real_c = helmlib._common
class _Core:   # a stand-in core: the key's (lines, why) as config_read gives them, never the suite's config dir
    def __init__(self, got): self.got = got
    def config_read(self, name): assert name == "helm/listen", name; return self.got
for got, off in (((None, None), False), ((["on"], None), False), ((["off"], None), True), ((["OFF"], None), True),
                 ((None, "unreadable"), True)):
    helmlib._common = lambda got=got: _Core(got)
    assert h._listen_off() is off, (got, off)
def _no_core():
    raise ImportError("no core")
helmlib._common = _no_core
assert h._listen_off(), "no core"
helmlib._common = real_c
# a Course page's Save that keel's watch noted (page_saves_note): a rung per item, the newest Save of an item wins, none
# past PAGE_RUNG_HOURS, a torn line skipped, read_receipts carries them, and none of a guarded repo leaves this host
ms7 = work / "memo-state-7e"; ms7.mkdir(exist_ok=True)
old_ms7 = os.environ.get("MEMO_STATE_DIR"); os.environ["MEMO_STATE_DIR"] = str(ms7)
now7 = time.time()
(ms7 / "page-saves.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"at": now7 - 60, "keys": ["demo@claude/x:docs/a.md"], "items": {"D1": "A", "D2": "words"}},
    {"at": now7 - 10, "keys": ["demo@claude/x:docs/a.md"], "items": {"D1": "B"}},
    {"at": now7 - (h.PAGE_RUNG_HOURS + 1) * 3600, "keys": ["demo@claude/x:docs/a.md"], "items": {"D3": "C"}},
    {"at": now7 - 5, "keys": ["hushrepo@claude/x:docs/b.md"], "items": {"D1": "A"}},
]) + "\nnot json\n")
pr7 = h.page_rungs(now7)
assert sorted(pr7) == ["page:demo@claude/x:docs/a.md#D1", "page:demo@claude/x:docs/a.md#D2", "page:hushrepo@claude/x:docs/b.md#D1"], pr7
assert pr7["page:demo@claude/x:docs/a.md#D1"]["pick"] == "B" and pr7["page:demo@claude/x:docs/a.md#D1"]["key"] == "demo@claude/x:docs/a.md#D1", pr7
assert sorted(h.public_receipts(pr7)) == ["page:demo@claude/x:docs/a.md#D1", "page:demo@claude/x:docs/a.md#D2"], h.public_receipts(pr7)
assert "page:demo@claude/x:docs/a.md#D2" in h.read_receipts(root), sorted(h.read_receipts(root))
assert pr7["page:demo@claude/x:docs/a.md#D1"]["owner"] is False and "hash" not in pr7["page:demo@claude/x:docs/a.md#D1"]   # an older note
# issue [page-rung-outcome]: the lookout's line per Save seq (keel's page_saves_outcome) turns the Save's rung taken,
# refused or held, the newest word winning and its why scrubbed, matched by the page's first 8 and the seq; a rung
# carries keel's owner verdict and the item's hash at the page's commit (issue [donemap-hash])
os.rename(ms7 / "page-saves.jsonl", ms7 / "page-saves.jsonl.before")
(ms7 / "page-saves.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"at": now7 - 50, "space": "sp-77777777-full", "seq": 3, "keys": ["demo@claude/o:docs/o.md"], "items": {"D1": "A", "D2": "B"},
     "from": "owner", "owner": True, "hashes": {"demo@claude/o:docs/o.md": {"D1": "a1"}}},
    {"at": now7 - 40, "space": "sp-77777777-full", "seq": 4, "keys": ["demo@claude/o:docs/p.md"], "items": {"D1": "C"}, "from": "alex", "owner": False},
    {"at": now7 - 30, "space": "sp-77777777-full", "seq": 5, "keys": ["demo@claude/o:docs/q.md"], "items": {"D1": "A"}, "from": "owner", "owner": True},
    {"at": now7 - 20, "space": "sp-77777777-full", "seq": 3, "outcome": "held", "why": "refused: held by session 1234"},
    {"at": now7 - 10, "space": "sp-77777777-full", "seq": 3, "outcome": "refused", "why": "a heading at /tmp/w/demo/docs/o.md"},
    {"at": now7 - 10, "space": "sp-77777777-full", "seq": 5, "outcome": "taken"},
    {"at": now7 - 10, "space": "sp-other-page", "seq": 4, "outcome": "refused", "why": "another page's Save"},
]) + "\n")
pr7o = h.page_rungs(now7)
o1, o2 = pr7o["page:demo@claude/o:docs/o.md#D1"], pr7o["page:demo@claude/o:docs/o.md#D2"]
assert (o1["state"], o1["status"], o1["owner"], o1["hash"]) == ("refused", "refused", True, "a1"), o1
assert o1["why"].startswith("a heading at ") and "/tmp" not in o1["why"], o1
assert o2["state"] == "refused" and "hash" not in o2, o2
assert (pr7o["page:demo@claude/o:docs/p.md#D1"]["state"], pr7o["page:demo@claude/o:docs/p.md#D1"]["owner"]) == ("page", False)
assert pr7o["page:demo@claude/o:docs/q.md#D1"]["state"] == "taken" and "why" not in pr7o["page:demo@claude/o:docs/q.md#D1"]
# the review loop: an outcome takes only its own Save's word (`save_at` the Save's time; a row with none, written no
# earlier than it; one naming it, whatever this host's clock said: round 2, a lagging host's own outcome), so a
# seq used again (a lost space, a restarted room) never borrows an older Save's fate; `taken` beats another host's
# `held` of the same Save; an item the pass kept the doc's own answer for is refused, with the pass's why
(ms7 / "page-saves.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"at": now7 - 100, "space": "sp-77777777-full", "seq": 6, "outcome": "refused", "save_at": now7 - 100, "why": "the old Save"},
    {"at": now7 - 9, "space": "sp-77777777-full", "seq": 6, "keys": ["demo@claude/o:docs/r.md"], "items": {"D1": "A"}, "owner": True},
    {"at": now7 - 5, "space": "sp-77777777-full", "seq": 6, "outcome": "refused", "save_at": now7 - 100, "why": "the old Save again"},
    {"at": now7 - 8, "space": "sp-77777777-full", "seq": 7, "keys": ["demo@claude/o:docs/s.md"], "items": {"D1": "A"}, "owner": True},
    {"at": now7 - 7, "space": "sp-77777777-full", "seq": 7, "outcome": "taken", "save_at": now7 - 8, "kept": {}},
    {"at": now7 - 4, "space": "sp-77777777-full", "seq": 7, "outcome": "held", "save_at": now7 - 8, "why": "refused: host rule"},
    {"at": now7 - 6, "space": "sp-77777777-full", "seq": 8, "keys": ["demo@claude/o:docs/t.md"], "items": {"D1": "A", "D2": "B"}, "owner": True},
    {"at": now7 - 5, "space": "sp-77777777-full", "seq": 8, "outcome": "taken", "save_at": now7 - 6,
     "kept": {"D2": "git changed it after the page's commit"}},
    {"at": now7 - 3, "space": "sp-77777777-full", "seq": 9, "keys": ["demo@claude/o:docs/u.md"], "items": {"D1": "A"}, "owner": True},
    {"at": now7 - 40, "space": "sp-77777777-full", "seq": 9, "outcome": "refused", "save_at": now7 - 3, "why": "a lagging clock"},
]) + "\n")
pr7s = h.page_rungs(now7)
assert pr7s["page:demo@claude/o:docs/r.md#D1"]["state"] == "page", pr7s["page:demo@claude/o:docs/r.md#D1"]
assert pr7s["page:demo@claude/o:docs/s.md#D1"]["state"] == "taken", pr7s["page:demo@claude/o:docs/s.md#D1"]
assert pr7s["page:demo@claude/o:docs/t.md#D1"]["state"] == "taken", pr7s["page:demo@claude/o:docs/t.md#D1"]
t2 = pr7s["page:demo@claude/o:docs/t.md#D2"]
assert t2["state"] == "refused" and "git changed it after the page's commit" in t2["why"], t2
assert pr7s["page:demo@claude/o:docs/u.md#D1"]["state"] == "refused", pr7s["page:demo@claude/o:docs/u.md#D1"]
# issue [page-outcome-m19-space]: a Save carried from a lost space (M19) was noted under that space; keel's outcome names
# the space it was drained from, not the pin's new one, so its rung reads refused, never answered for 6 h
(ms7 / "page-saves.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"at": now7 - 9, "space": "sp-01d01d01-full", "seq": 2, "keys": ["demo@claude/o:docs/m.md"], "items": {"D1": "A"}, "owner": True},
    {"at": now7 - 4, "space": "sp-01d01d01-full", "seq": 2, "outcome": "refused", "save_at": now7 - 9, "why": "D1 is closed"},
    {"at": now7 - 4, "space": "sp-1e01e01e-full", "seq": 2, "outcome": "taken", "save_at": now7 - 2},
]) + "\n")
m19 = h.page_rungs(now7)["page:demo@claude/o:docs/m.md#D1"]
assert (m19["state"], m19["why"]) == ("refused", "D1 is closed"), m19
os.replace(ms7 / "page-saves.jsonl.before", ms7 / "page-saves.jsonl")
# a page deployed on a peer is watched there: the listener reads the peer's note over ssh into the cache, a change says so,
# the same lines again say nothing, and a peer that does not answer keeps its last lines
import asklib
real_ph, real_ps = asklib.peer_hosts, asklib.peer_ssh
answers7 = {"far": json.dumps({"at": now7 - 3, "keys": ["demo@claude/y:docs/c.md"], "items": {"D4": "C"}}) + "\n"}
asklib.peer_hosts = lambda: {"far": "far-alias"}
asklib.peer_ssh = lambda alias, argv, script, timeout=0: (answers7["far"], None) if alias == "far-alias" and "page-saves.jsonl" in script else (None, "no")
assert h.poll_peer_page_saves() is True and h.poll_peer_page_saves() is False
assert h.page_rungs(now7)["page:demo@claude/y:docs/c.md#D4"]["pick"] == "C", sorted(h.page_rungs(now7))
asklib.peer_ssh = lambda *a, **k: (None, "ssh far-alias: timeout")
assert h.poll_peer_page_saves() is False and "page:demo@claude/y:docs/c.md#D4" in h.page_rungs(now7)
asklib.peer_hosts, asklib.peer_ssh = real_ph, real_ps
if old_ms7 is None:
    os.environ.pop("MEMO_STATE_DIR", None)
else:
    os.environ["MEMO_STATE_DIR"] = old_ms7
# a receipt that moves no card still makes a new version of the board (review item 10)
base_st = {"columns": [], "queue": {}, "receipts": {"r1": {"id": "r1", "state": "sent"}}}
assert h.board_sig(base_st) != h.board_sig(dict(base_st, receipts={"r1": {"id": "r1", "state": "refused"}}))
# a room hail is the deploying host's alone: a host reading the room through helm/board-space leaves it (review item 17)
hail_env = os.environ.pop("HELM_HAIL", None)
bs17 = {"receipts": {}, "drained": {}}
assert h._drain_hail({"id": "ev-17", "kind": "hail", "key": "pr:https://example.invalid/pr/17", "session": "0f3c2a1e-1111-4222-8333-444455556666"}, bs17, time.time(), signed=False) is False and not bs17["drained"]
if hail_env is not None:
    os.environ["HELM_HAIL"] = hail_env
# the checkout a doc's answers go to: of two that share a name (a private repo and its twin), the one holding the branch
helmlib.guarded, helmlib.guard_unread = real_g, real_u
twin = work / "twin" / "demo"
subprocess.run(G + ["init", "-q", "-b", "main", str(twin)], check=True)
assert h._drain_top(k, [twin, h1], branch) == h1 and h._drain_top(k, [h1, twin], branch) == h1 and h._drain_top(k, [twin], branch) == twin
# a fetch that failed (the network, not the doc) leaves the answer undrained for the next pass, never refused for good
cut = work / "cut" / "demo"
subprocess.run(G + ["init", "-q", "-b", "main", str(cut)], check=True)
subprocess.run(G + ["-C", str(cut), "remote", "add", "origin", str(work / "gone.git")], check=True)
helmlib.repo_tops = lambda: {"demo": [cut]}
root_cut = work / "cache-cut"; root_cut.mkdir(parents=True, exist_ok=True)
h.append_local_action({"v": 1, "id": "ev-cut", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A", "road": "board (signed)"}, root_cut)
res_cut = h.act_drain(root=root_cut)
assert "ev-cut" not in h.read_board_state(root_cut)["drained"] and res_cut["receipts"]["ev-cut"]["state"] == "retry", res_cut
helmlib.repo_tops = real_t
# finish review, round 1: a clone whose origin lacks the branch (the host that made it has not pushed yet) leaves the
# answer undrained for that host, never refused "no local branch" for good
nob_o = work / "nob.git"
subprocess.run(G + ["init", "-q", "--bare", "-b", "main", str(nob_o)], check=True)
nob = work / "nob" / "demo"
subprocess.run(G + ["init", "-q", "-b", "main", str(nob)], check=True)
subprocess.run(G + ["-C", str(nob), "remote", "add", "origin", str(nob_o)], check=True)
subprocess.run(G + ["-C", str(nob), "commit", "-q", "--allow-empty", "-m", "init"], check=True)
subprocess.run(G + ["-C", str(nob), "push", "-q", "-u", "origin", "main"], check=True)
helmlib.repo_tops = lambda: {"demo": [nob]}
root_nob = work / "cache-nob"; root_nob.mkdir(parents=True, exist_ok=True)
h.append_local_action({"v": 1, "id": "ev-nob", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A", "road": "board (signed)"}, root_nob)
res_nob = h.act_drain(root=root_nob)
assert "ev-nob" not in h.read_board_state(root_nob)["drained"] and res_nob["receipts"]["ev-nob"]["state"] == "retry", res_nob
# Retained answers do not expire with their old branch: the words and reason remain available for retry.
helmlib.repo_tops = lambda: {"demo": [nob]}
h.append_local_action({"v": 1, "id": "ev-nob-old", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A",
                       "at": int(time.time()) - (h.RECEIPT_DAYS + 1) * 86400, "road": "board (signed)"}, root_nob)
res_nob2 = h.act_drain(root=root_nob)["receipts"]
assert res_nob2["ev-nob-old"]["state"] == "retry" and res_nob2["ev-nob-old"]["answer_retry"], res_nob2.get("ev-nob-old")
assert "ev-nob" not in h.read_board_state(root_nob)["drained"]
assert h.BRANCH_NOWHERE_WHY.startswith("the branch is gone from origin")   # board.js FINAL_RE's word
helmlib.repo_tops = real_t
helmlib.repo_tops = real_t
# A branch origin dropped with a stale tracking ref here retains its answer for retry, and is
# never pushed back to origin by keel's plumb road
gone_o = work / "gone.git"
subprocess.run(G + ["clone", "-q", "--bare", str(orig), str(gone_o)], check=True)
gone_c = work / "gone" / "demo"
subprocess.run(G + ["clone", "-q", str(gone_o), str(gone_c)], check=True)
subprocess.run(G + ["-C", str(gone_o), "update-ref", "-d", "refs/heads/" + branch], check=True)
helmlib.repo_tops = lambda: {"demo": [gone_c]}
root_gone = work / "cache-gone"; root_gone.mkdir(parents=True, exist_ok=True)
h.append_local_action({"v": 1, "id": "ev-gone", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A", "road": "board (signed)"}, root_gone)
res_gone = h.act_drain(root=root_gone)["receipts"]
assert res_gone["ev-gone"]["state"] == "retry" and "absent from origin" in res_gone["ev-gone"]["why"], res_gone
assert subprocess.run(["git", "-C", str(gone_o), "rev-parse", "-q", "--verify", "refs/heads/" + branch], capture_output=True).returncode != 0
helmlib.repo_tops = real_t
# A peer whose drain made the local branch keeps its upstream. Once the branch disappears and a prune drops
# its tracking ref, a later answer retains a retry receipt and never pushes the branch back.
pr_o = work / "prune.git"
subprocess.run(G + ["clone", "-q", "--bare", str(orig), str(pr_o)], check=True)
pr_c = work / "prune" / "demo"
subprocess.run(G + ["clone", "-q", str(pr_o), str(pr_c)], check=True)
helmlib.repo_tops = lambda: {"demo": [pr_c]}
root_pr = work / "cache-prune"; root_pr.mkdir(parents=True, exist_ok=True)
h.append_local_action({"v": 1, "id": "ev-pr1", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A", "road": "board (signed)"}, root_pr)
h.act_drain(root=root_pr)   # D3 is answered on origin by now: what this pass leaves is the local branch the drain made
assert subprocess.run(["git", "-C", str(pr_c), "config", "--get", "branch.%s.merge" % branch], capture_output=True, text=True).stdout.strip() == "refs/heads/" + branch
subprocess.run(G + ["-C", str(pr_o), "update-ref", "-d", "refs/heads/" + branch], check=True)
subprocess.run(G + ["-C", str(pr_c), "fetch", "-q", "--prune", "origin"], check=True)
h.append_local_action({"v": 1, "id": "ev-pr2", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "B", "road": "board (signed)"}, root_pr)
res_pr = h.act_drain(root=root_pr)["receipts"]
assert res_pr["ev-pr2"]["state"] == "retry" and "absent from origin" in res_pr["ev-pr2"]["why"], res_pr["ev-pr2"]
assert subprocess.run(["git", "-C", str(pr_o), "rev-parse", "-q", "--verify", "refs/heads/" + branch], capture_output=True).returncode != 0
# An archive does not grant a stale-branch write after the tracking ref and config disappear:
# the answer and retry reason remain, without recreating the branch.
ar_o = work / "archive.git"
subprocess.run(G + ["clone", "-q", "--bare", str(orig), str(ar_o)], check=True)
ar_c = work / "archive" / "demo"
subprocess.run(G + ["clone", "-q", str(ar_o), str(ar_c)], check=True)
ar_sha = subprocess.check_output(G + ["-C", str(ar_c), "rev-parse", "refs/remotes/origin/" + branch], text=True).strip()
subprocess.run(G + ["-C", str(ar_c), "update-ref", "refs/archive/" + branch, ar_sha], check=True)
subprocess.run(G + ["-C", str(ar_o), "update-ref", "-d", "refs/heads/" + branch], check=True)
subprocess.run(G + ["-C", str(ar_c), "fetch", "-q", "--prune", "origin"], check=True)
helmlib.repo_tops = lambda: {"demo": [ar_c]}
root_ar = work / "cache-archive"; root_ar.mkdir(parents=True, exist_ok=True)
h.append_local_action({"v": 1, "id": "ev-ar", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A", "road": "board (signed)"}, root_ar)
res_ar = h.act_drain(root=root_ar)["receipts"]
assert res_ar["ev-ar"]["state"] == "retry" and "absent from origin" in res_ar["ev-ar"]["why"], res_ar.get("ev-ar")
assert subprocess.run(["git", "-C", str(ar_o), "rev-parse", "-q", "--verify", "refs/heads/" + branch], capture_output=True).returncode != 0
helmlib.repo_tops = real_t
# …and a branch never pushed that tracks origin/main is no landed branch: never refused gone
tm_o = work / "tracks.git"
subprocess.run(G + ["init", "-q", "--bare", "-b", "main", str(tm_o)], check=True)
tm = work / "tracks" / "demo"
subprocess.run(G + ["init", "-q", "-b", "main", str(tm)], check=True)
subprocess.run(G + ["-C", str(tm), "remote", "add", "origin", str(tm_o)], check=True)
subprocess.run(G + ["-C", str(tm), "commit", "-q", "--allow-empty", "-m", "init"], check=True)
subprocess.run(G + ["-C", str(tm), "push", "-q", "-u", "origin", "main"], check=True)
subprocess.run(G + ["-C", str(tm), "checkout", "-q", "-b", branch, "origin/main"], check=True)
(tm / "docs").mkdir(parents=True, exist_ok=True); (tm / "docs" / "d.md").write_text(doc_text)
subprocess.run(G + ["-C", str(tm), "add", "-A"], check=True)
subprocess.run(G + ["-C", str(tm), "commit", "-q", "-m", "add doc"], check=True)
subprocess.run(G + ["-C", str(tm), "checkout", "-q", "main"], check=True)
helmlib.repo_tops = lambda: {"demo": [tm]}
root_tm = work / "cache-tracks"; root_tm.mkdir(parents=True, exist_ok=True)
h.append_local_action({"v": 1, "id": "ev-tm", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A", "road": "board (signed)"}, root_tm)
res_tm = h.act_drain(root=root_tm)["receipts"]
assert (res_tm.get("ev-tm") or {}).get("state") == "retry" and "absent from origin" in res_tm["ev-tm"]["why"], res_tm
helmlib.repo_tops = real_t
# round 2's review, item 2: the same envelope twice in one pass is one answer, never superseded by itself
acc2, bs2 = [], {"receipts": {}, "drained": {}}
assert h._newest(acc2, "ev-same", {"at": 100}, "D1", bs2, doc_key, 1.0) is True
acc2.append(("ev-same", {"at": 100}, "D1"))
assert h._newest(acc2, "ev-same", {"at": 200}, "D1", bs2, doc_key, 1.0) is False and not bs2["drained"] and len(acc2) == 1, (acc2, bs2)
# item 3: a guard list that will not read leaves the answer undrained, never refused "guarded" for good
helmlib.guard_unread = lambda *a, **k: True
root_gu = work / "cache-gu"; root_gu.mkdir(parents=True, exist_ok=True)
h.append_local_action({"v": 1, "id": "ev-gu", "kind": "answer", "key": doc_key + "#D3", "hash": decs["D3"]["hash"], "text": "A", "road": "board (signed)"}, root_gu)
res_gu = h.act_drain(root=root_gu)
assert "ev-gu" not in h.read_board_state(root_gu)["drained"] and "ev-gu" not in res_gu["receipts"], res_gu
helmlib.guard_unread = real_u
# item 10: the cache purged, the Later rows read back from their copy beside the log
lat_before = h.read_board_state(root)["later"]
(root / "board-state.json").unlink()
assert h.read_board_state(root)["later"] == lat_before and lat_before, lat_before
h.write_board_state(dict(h.read_board_state(root)), root)
# item 15: one correction counted once; a resend of the same text is none
g6 = work / "g6-actions.jsonl"
g6.write_text("".join(json.dumps(x) + "\n" for x in (
    {"id": "g1", "kind": "answer", "key": "r@claude/x:d.md#D1", "text": "A", "corrections": 0},
    {"id": "g2", "kind": "answer", "key": "r@claude/x:d.md#D1", "text": "B", "corrections": 1},
    {"id": "g3", "kind": "answer", "key": "r@claude/x:d.md#D2", "text": "A", "corrections": 0},
    {"id": "g4", "kind": "answer", "key": "r@claude/x:d.md#D2", "text": "A", "corrections": 0})))
root_g6 = work / "cache-g6"; root_g6.mkdir(parents=True, exist_ok=True)
os.environ["HELM_ACTIONS_FILE"] = str(g6)
try:
    g6_st = h.act_stats(root=root_g6, as_json=True)
finally:
    os.environ.pop("HELM_ACTIONS_FILE", None)
g6_st = json.loads(g6_st) if isinstance(g6_st, str) else g6_st
assert g6_st["G6"]["corrections"] == 1, g6_st
# D6's item 6: A, B, A in each answer's own time is two changes, though appended A, A, B (a late drain)
g6.write_text("".join(json.dumps(x) + "\n" for x in (
    {"id": "o1", "kind": "answer", "key": "r@claude/x:d.md#D1", "text": "A", "at": 100},
    {"id": "o3", "kind": "answer", "key": "r@claude/x:d.md#D1", "text": "A", "at": 300},
    {"id": "o2", "kind": "answer", "key": "r@claude/x:d.md#D1", "text": "B", "at": 200})))
root_g6b = work / "cache-g6b"; root_g6b.mkdir(parents=True, exist_ok=True)
os.environ["HELM_ACTIONS_FILE"] = str(g6)
try:
    g6_st = h.act_stats(root=root_g6b, as_json=True)
finally:
    os.environ.pop("HELM_ACTIONS_FILE", None)
g6_st = json.loads(g6_st) if isinstance(g6_st, str) else g6_st
assert g6_st["G6"]["corrections"] == 2, g6_st
# item 14: a branch ahead of origin only by a board commit whose Board-Event origin holds settles to origin
ah = work / "ahead" / "demo"
subprocess.run(G + ["clone", "-q", str(orig), str(ah)], check=True)
subprocess.run(G + ["-C", str(ah), "branch", "-q", branch, "refs/remotes/origin/" + branch], check=True)
ev_on = sorted(h._board_events_on(ah, branch, "docs/d.md"))[0]
side = subprocess.check_output(G + ["-C", str(ah), "commit-tree", "%s^{tree}" % branch, "-p", branch, "-m", "replayed\n\nBoard-Event: %s\n" % ev_on], text=True).strip()
subprocess.run(G + ["-C", str(ah), "branch", "-f", branch, side], check=True)
assert h._settle_replayed(k, ah, branch, "docs/d.md") is True
assert subprocess.check_output(G + ["-C", str(ah), "rev-parse", branch], text=True) == subprocess.check_output(G + ["-C", str(ah), "rev-parse", "refs/remotes/origin/" + branch], text=True)
side2 = subprocess.check_output(G + ["-C", str(ah), "commit-tree", "%s^{tree}" % branch, "-p", branch, "-m", "a local answer\n\nBoard-Event: ev-not-on-origin\n"], text=True).strip()
subprocess.run(G + ["-C", str(ah), "branch", "-f", branch, side2], check=True)
assert h._settle_replayed(k, ah, branch, "docs/d.md") is False   # an id origin lacks: kept, refused "diverged" as before
# D6's item 1: two hosts drained two docs at once; origin's newer commit is the other doc's, and the local replay of it
# (a sibling of origin's tip, so "diverged") settles though its Board-Event sits in no commit of docs/d.md
subprocess.run(G + ["-C", str(ah), "branch", "-f", branch, "refs/remotes/origin/" + branch], check=True)
o_tip = subprocess.check_output(G + ["-C", str(ah), "rev-parse", "refs/remotes/origin/" + branch], text=True).strip()
blob_e = subprocess.run(G + ["-C", str(ah), "hash-object", "-w", "--stdin"], input="# E\n", capture_output=True, text=True, check=True).stdout.strip()
idx_env = dict(os.environ, GIT_INDEX_FILE=str(work / "ah-e.index"))
subprocess.run(G + ["-C", str(ah), "read-tree", o_tip], env=idx_env, check=True)
subprocess.run(G + ["-C", str(ah), "update-index", "--add", "--cacheinfo", "100644,%s,docs/e.md" % blob_e], env=idx_env, check=True)
tree_e = subprocess.check_output(G + ["-C", str(ah), "write-tree"], env=idx_env, text=True).strip()
o_new = subprocess.check_output(G + ["-C", str(ah), "commit-tree", tree_e, "-p", o_tip, "-m", "the other doc\n\nBoard-Event: ev-other-doc\n"], text=True).strip()
subprocess.run(G + ["-C", str(ah), "update-ref", "refs/remotes/origin/" + branch, o_new], check=True)
side3 = subprocess.check_output(G + ["-C", str(ah), "commit-tree", tree_e, "-p", o_tip, "-m", "the other doc, this host's\n\nBoard-Event: ev-other-doc\n"], text=True).strip()
subprocess.run(G + ["-C", str(ah), "branch", "-f", branch, side3], check=True)
assert "ev-other-doc" not in h._board_events_on(ah, branch, "docs/d.md")
assert h._settle_replayed(k, ah, branch, "docs/d.md") is True
assert subprocess.check_output(G + ["-C", str(ah), "rev-parse", branch], text=True).strip() == o_new
# the D6 round's review: a replayed event's original buried past 200 commits of a busy branch still settles
deep = o_new
for i in range(210):
    deep = subprocess.check_output(G + ["-C", str(ah), "commit-tree", tree_e, "-p", deep, "-m", "checkpoint %d" % i], text=True).strip()
subprocess.run(G + ["-C", str(ah), "update-ref", "refs/remotes/origin/" + branch, deep], check=True)
subprocess.run(G + ["-C", str(ah), "branch", "-f", branch, side3], check=True)
assert "ev-other-doc" not in h._board_events_on(ah, branch)
assert h._settle_replayed(k, ah, branch, "docs/d.md") is True
assert subprocess.check_output(G + ["-C", str(ah), "rev-parse", branch], text=True).strip() == deep
# the D6 round's review: an `at` of ±inf reads as 0, as NaN does (the held road's int() of it raised)
assert [h._at({"at": v}) for v in ("1e999", "-Infinity", float("inf"), "nan", 12)] == [0.0, 0.0, 0.0, 0.0, 12.0]
# the D6 round's review: a push that loses a two-host race reads origin again: the other host pushed these very ids,
# so the receipt is pushed (with origin's sha) and this host's branch settles to origin's, never "not pushed" for good
import re
race_b = "claude/laptop/2026-11-02-race"
subprocess.run(G + ["-C", str(h1), "branch", "-q", race_b, "main"], check=True)
blob_r = subprocess.run(G + ["-C", str(h1), "hash-object", "-w", "--stdin"], input=doc_text, capture_output=True, text=True, check=True).stdout.strip()
idx_r = dict(os.environ, GIT_INDEX_FILE=str(work / "race.index"))
subprocess.run(G + ["-C", str(h1), "read-tree", "main"], env=idx_r, check=True)
subprocess.run(G + ["-C", str(h1), "update-index", "--add", "--cacheinfo", "100644,%s,docs/d.md" % blob_r], env=idx_r, check=True)
tree_r = subprocess.check_output(G + ["-C", str(h1), "write-tree"], env=idx_r, text=True).strip()
base_r = subprocess.check_output(G + ["-C", str(h1), "commit-tree", tree_r, "-p", "main", "-m", "race doc"], text=True).strip()
subprocess.run(G + ["-C", str(h1), "branch", "-f", race_b, base_r], check=True)
subprocess.run(G + ["-C", str(h1), "push", "-q", "origin", race_b], check=True)
doc_key_r = "demo@%s:docs/d.md" % race_b
real_commit = k.plumb_commit
other = {}
def racing_commit(loc, new_text, what, **kw):
    # the other host commits and pushes the same Board-Event ids first, between this host's fetch and its push
    ids = re.findall(r"^Board-Event:[ \t]*(\S+)", k.TAKEN_BY, re.M)
    b2 = subprocess.run(G + ["-C", str(h1), "hash-object", "-w", "--stdin"], input=new_text, capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(G + ["-C", str(h1), "read-tree", base_r], env=idx_r, check=True)
    subprocess.run(G + ["-C", str(h1), "update-index", "--add", "--cacheinfo", "100644,%s,docs/d.md" % b2], env=idx_r, check=True)
    t2 = subprocess.check_output(G + ["-C", str(h1), "write-tree"], env=idx_r, text=True).strip()
    other["sha"] = subprocess.check_output(G + ["-C", str(h1), "commit-tree", t2, "-p", base_r, "-m", "the other host\n\n" + "".join("Board-Event: %s\n" % i for i in ids)], text=True).strip()
    subprocess.run(G + ["-C", str(h1), "push", "-q", "origin", "%s:refs/heads/%s" % (other["sha"], race_b)], check=True)
    return real_commit(loc, new_text, what, **kw)
k.plumb_commit = racing_commit
helmlib.repo_tops = lambda: {"demo": [h1]}
root_race = work / "cache-race"; root_race.mkdir(parents=True, exist_ok=True)
try:
    h.append_local_action({"v": 1, "id": "ev-race", "kind": "answer", "key": doc_key_r + "#D1", "hash": decs["D1"]["hash"], "text": "A — fast", "road": "board (signed)", "at": 1700000300}, root_race)
    res_race = h.act_drain(root=root_race)["receipts"]
finally:
    k.plumb_commit = real_commit
    helmlib.repo_tops = real_t
assert res_race["ev-race"]["state"] == "pushed" and res_race["ev-race"]["sha"] == other["sha"][:7], res_race["ev-race"]
assert res_race["ev-race"]["env_at"] == 1700000300, res_race["ev-race"]
assert subprocess.check_output(G + ["-C", str(h1), "rev-parse", race_b], text=True).strip() == other["sha"]
# the D6 round's review, round 2: a worktree whose git will not read (ask's git() exits) refuses that id, never an exit
# that ends the poll
wt8 = work / "wt-race"
subprocess.run(G + ["-C", str(h1), "worktree", "add", "-q", str(wt8), race_b], check=True)
k.holder = lambda wt, me=False: {"session": "s-race-5678"} if Path(wt).resolve() == wt8.resolve() else None
helmlib.repo_tops = lambda: {"demo": [h1]}
root_h8 = work / "cache-h8"; root_h8.mkdir(parents=True, exist_ok=True)
real_ask_mod = h._ask_mod
try:
    pf8 = h._ask_mod().pending_file(wt8)
    class Exits:
        def __getattr__(self, n):
            return getattr(real_ask_mod(), n)
        def add_pending(self, *a, **kw):
            raise SystemExit("ask: git rev-parse --absolute-git-dir: fatal: not a git repository")
    h._ask_mod = lambda: Exits()
    h.append_local_action({"v": 1, "id": "ev-sx", "kind": "answer", "key": doc_key_r + "#D2", "hash": decs["D2"]["hash"], "text": "B — two", "road": "board (signed)"}, root_h8)
    r8 = h.act_drain(root=root_h8)["receipts"]
    assert r8["ev-sx"]["state"] == "refused" and r8["ev-sx"]["why"].startswith("the worktree's git will not read (SystemExit)"), r8["ev-sx"]
    h._ask_mod = real_ask_mod
    # the pending row carries its Board-Event id, so ask apply can drop it once origin holds that id
    h.append_local_action({"v": 1, "id": "ev-evrow", "kind": "answer", "key": doc_key_r + "#D2", "hash": decs["D2"]["hash"], "text": "B — two", "road": "board (signed)"}, root_h8)
    h.act_drain(root=root_h8)
    assert any(json.loads(l).get("event") == "ev-evrow" for l in pf8.read_text().splitlines()), pf8.read_text()
finally:
    h._ask_mod = real_ask_mod
    k.holder = real_holder
    helmlib.repo_tops = real_t
    subprocess.run(G + ["-C", str(h1), "worktree", "remove", "--force", str(wt8)], check=True)
# a push that failed: the answer is drained again next pass onto origin's tip, its receipt "retry", the branch back at
# origin's; with the push back, the next pass pushes it. This one was refused "diverged" by an older drain first, so its
# drained mark must leave the copy beside the log too, though the retry's receipt replaced the requeued one (idea-start S3)
helmlib.repo_tops = lambda: {"demo": [h1]}
root_rt = work / "cache-retry"; root_rt.mkdir(parents=True, exist_ok=True)
subprocess.run(G + ["-C", str(h1), "remote", "set-url", "--push", "origin", str(work / "no-such.git")], check=True)
helmlib.repo_tops = lambda: {"demo": [h1]}
try:
    h.append_local_action({"v": 1, "id": "ev-retry", "kind": "answer", "key": doc_key_r + "#D3", "hash": decs["D3"]["hash"], "text": "B — beta", "road": "board (signed)", "at": 1700000400}, root_rt)
    st_rt = h.read_board_state(root_rt)
    st_rt["receipts"]["ev-retry"] = {"id": "ev-retry", "kind": "answer", "state": "refused", "status": "refused", "why": h.DIVERGED_WHY, "at": time.time()}
    st_rt["drained"]["ev-retry"] = time.time()
    h.write_board_state(st_rt, root_rt)
    rr = h.act_drain(root=root_rt)["receipts"]
    assert rr["ev-retry"]["state"] == "retry" and "ev-retry" not in h.read_board_state(root_rt)["drained"], rr["ev-retry"]
    assert subprocess.check_output(G + ["-C", str(h1), "rev-parse", race_b], text=True).strip() == subprocess.check_output(G + ["-C", str(h1), "rev-parse", "refs/remotes/origin/" + race_b], text=True).strip()
finally:
    subprocess.run(G + ["-C", str(h1), "config", "--unset-all", "remote.origin.pushurl"], check=True)
rr = h.act_drain(root=root_rt)["receipts"]
assert rr["ev-retry"]["state"] == "pushed", rr["ev-retry"]
# round 3: a retry's receipt is saved and said though nothing drained; past RETRY_MAX passes the commit is kept,
# "not pushed", as before the retry road
subprocess.run(G + ["-C", str(h1), "remote", "set-url", "--push", "origin", str(work / "no-such.git")], check=True)
try:
    h.append_local_action({"v": 1, "id": "ev-cap", "kind": "answer", "key": doc_key_r + "#D2", "hash": decs["D2"]["hash"], "text": "A — one", "road": "board (signed)"}, root_rt)
    states = []
    for _ in range(h.RETRY_MAX + 1):
        rc_ = h.act_drain(root=root_rt)
        states.append(rc_["receipts"]["ev-cap"]["state"])
        if len(states) == 1:
            assert h.read_board_state(root_rt)["receipts"]["ev-cap"]["state"] == "retry" and any(l.startswith("ev-cap ") for l in rc_["lines"]), rc_
    assert states == ["retry"] * h.RETRY_MAX + ["not pushed"], states
    assert "ev-cap" in h.read_board_state(root_rt)["drained"]
finally:
    subprocess.run(G + ["-C", str(h1), "config", "--unset-all", "remote.origin.pushurl"], check=True)
    subprocess.run(G + ["-C", str(h1), "branch", "-f", race_b, "refs/remotes/origin/" + race_b], check=True)
# round 3: a signal's exit (ask poll's _poll_term: an int code) goes through the drain, never a refusal for good; a
# reader's (ask's git(): a string) refuses that doc
real_dds = h._drain_doc_saves
try:
    def _sig(*a, **kw):
        raise SystemExit(143)
    h._drain_doc_saves = _sig
    h.append_local_action({"v": 1, "id": "ev-term", "kind": "answer", "key": doc_key_r + "#D3", "hash": decs["D3"]["hash"], "text": "A — alpha", "road": "board (signed)"}, root_rt)
    try:
        h.act_drain(root=root_rt)
        code = None
    except SystemExit as e:
        code = e.code
    assert code == 143 and "ev-term" not in h.read_board_state(root_rt)["drained"], code
    def _git(*a, **kw):
        raise SystemExit("ask: git rev-parse: fatal")
    h._drain_doc_saves = _git
    rt_ = h.act_drain(root=root_rt)["receipts"]
    assert rt_["ev-term"]["state"] == "refused" and "SystemExit" in rt_["ev-term"]["why"], rt_["ev-term"]
finally:
    h._drain_doc_saves = real_dds
# the poll's deadline: with less than DRAIN_MIN_LEFT of it left, no doc is started; the answer waits for the next pass
h.append_local_action({"v": 1, "id": "ev-late", "kind": "answer", "key": doc_key_r + "#D2", "hash": decs["D2"]["hash"], "text": "B — two", "road": "board (signed)"}, root_rt)
rl = h.act_drain(root=root_rt, deadline=time.time() + 5)
assert "ev-late" not in rl["receipts"] and "ev-late" not in h.read_board_state(root_rt)["drained"], rl
helmlib.repo_tops = real_t
# a repo with no origin: the commit is the whole road, "committed", never a failed push
lo = work / "local-only" / "demo"
subprocess.run(G + ["init", "-q", "-b", "main", str(lo)], check=True)
subprocess.run(G + ["-C", str(lo), "commit", "-q", "--allow-empty", "-m", "init"], check=True)
subprocess.run(G + ["-C", str(lo), "checkout", "-q", "-b", race_b], check=True)
(lo / "docs").mkdir(parents=True, exist_ok=True)
(lo / "docs" / "d.md").write_text(doc_text)
subprocess.run(G + ["-C", str(lo), "add", "-A"], check=True)
subprocess.run(G + ["-C", str(lo), "commit", "-q", "-m", "doc"], check=True)
subprocess.run(G + ["-C", str(lo), "checkout", "-q", "main"], check=True)
helmlib.repo_tops = lambda: {"demo": [lo]}
root_lo = work / "cache-lo"; root_lo.mkdir(parents=True, exist_ok=True)
try:
    h.append_local_action({"v": 1, "id": "ev-lo", "kind": "answer", "key": doc_key_r + "#D1", "hash": decs["D1"]["hash"], "text": "A — fast", "road": "board (signed)"}, root_lo)
    rlo = h.act_drain(root=root_lo)["receipts"]
finally:
    helmlib.repo_tops = real_t
assert rlo["ev-lo"]["state"] == "committed" and not rlo["ev-lo"].get("why"), rlo["ev-lo"]

# 8. helm act --stats reports G2, G3, G4, and G6
r_stats = subprocess.run(cli + ["act", "--stats", "--json"], capture_output=True, text=True, timeout=15)
assert r_stats.returncode == 0, r_stats.stderr
st_json = json.loads(r_stats.stdout)
assert st_json["decisions"] >= 3 and st_json["G2"]["median_keys"] == 2.0 and st_json["G3"]["median_days"] == 1.0 and st_json["G4"]["p50_s"] == 1.1 and st_json["G6"]["corrections"] >= 1, st_json
r_txt = subprocess.run(cli + ["act", "--stats"], capture_output=True, text=True, timeout=15)
assert r_txt.returncode == 0 and "G2 keystrokes per decision:" in r_txt.stdout and "G3 wait asked to answered:" in r_txt.stdout and "G4 active seconds per decision:" in r_txt.stdout and "G6 corrections per 100 actions:" in r_txt.stdout, r_txt.stdout

print("PASS")
PY
python3 "$T/s4_act.py" "$B" "$T/s4" > "$T/s4.out" 2>&1; grep -q "^PASS$" "$T/s4.out" || sed "s/^/    /" "$T/s4.out" | tail -12
check "$(tail -1 "$T/s4.out")" "PASS" \
  "S4: board (signed) in OWNER_ROUTES; local server injects helm-token only over HTTP and checks Origin + X-Helm-Token; drainer commits and pushes with Saved-By/Saved-Items/Board-Event, dedupes across hosts, skips missing clones, refuses stale hash/already-answered/diverged/traversal, writes pending row for held worktree, drains room live_events and pushes helm-receipt, holds Later across aged-out poll rows and sibling keys, hails with pointer only, and reports G2/G3/G4/G6 in --stats"

echo "helm-board-ux S6: [helm-s4-s3s], skippers_view, reports_view (07:00 cut), K6/scope fencing, board_sig, POST /action open (code -n -g), and skipper hail pointer"
cat > "$T/s6_py.py" <<'PY'
import datetime as dt, io, json, os, re, socket, subprocess, sys, time, zoneinfo
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
import helmlib, helm_render as h, leaselib, skipperlib

work = Path(sys.argv[2]); work.mkdir(parents=True, exist_ok=True)
G = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]

# 1. [helm-s4-s3s] part (a): open_page's early return when an older server cannot be stopped still starts act_listen
root = work / "cache-s6"; (root / "overview").mkdir(parents=True, exist_ok=True)
(root / "overview-space.txt").write_text("space-s6\n")
pf = root / ".server.json"
lport = 43991
me = str((Path(sys.argv[1]) / "helm_render.py").resolve())
pf.write_text(json.dumps({"pid": os.getpid(), "port": lport, "code": "older", "script": me}))
real_root, real_popen, real_take, real_ans = h.cache_root, subprocess.Popen, h._take_port, h._answers
spawned = []
def fake_popen(cmd, *a, **kw):
    if isinstance(cmd, (list, tuple)) and any(x in ("listen", "serve") for x in cmd):
        spawned.append(list(cmd))
        return SimpleNamespace(pid=99991)
    return real_popen(cmd, *a, **kw)
h.cache_root = lambda: root
h._take_port = lambda s, r: lport + 1
h._answers = lambda p: int(p or 0) == lport
os.environ.pop("PLAN_NO_DEPLOY", None)
os.environ["SPACESHEEP_KEY"] = "ss_k"
subprocess.Popen = fake_popen
try:
    url = h.open_page()
    assert url == "http://localhost:%d/overview/index.html" % lport, url
    assert any("listen" in c for c in spawned) and not any("serve" in c for c in spawned), spawned
    assert json.loads((root / ".listen.json").read_text())["pid"] == 99991
finally:
    subprocess.Popen, h._take_port, h._answers = real_popen, real_take, real_ans
    os.environ["PLAN_NO_DEPLOY"] = "1"
    os.environ.pop("SPACESHEEP_KEY", None)

# 1b. [helm-s4-s3s] part (b): an owner ask card whose doc no rendering host reads keeps k<15 hex> for snooze, while answers refuse "no item hash", never "changed"; real c-prefixed 16-hex item_hash succeeds
own = h.board_columns()[0]
orig_repo = work / "orig.git"; clone_repo = work / "demo"
subprocess.run(G + ["init", "-q", "--bare", "-b", "main", str(orig_repo)], check=True)
subprocess.run(G + ["init", "-q", "-b", "main", str(clone_repo)], check=True)
subprocess.run(G + ["-C", str(clone_repo), "remote", "add", "origin", str(orig_repo)], check=True)
subprocess.run(G + ["-C", str(clone_repo), "commit", "-q", "--allow-empty", "-m", "init"], check=True)
subprocess.run(G + ["-C", str(clone_repo), "push", "-q", "-u", "origin", "main"], check=True)
br_s3 = "claude/laptop/2026-11-02-unread"
subprocess.run(G + ["-C", str(clone_repo), "checkout", "-q", "-b", br_s3], check=True)
(clone_repo / "docs").mkdir(parents=True, exist_ok=True)
# Find a decision heading whose real 16-hex helmlib.item_hash starts with 'c' so we verify c[0-9a-f]{15} is never rejected
k_mod = h._keel()
c_title = next("Road %d?" % idx for idx in range(200)
               if helmlib.doc_decisions(k_mod, "# Unread\n\n## Decisions\n\n- **D1 — Road %d?**\n  - A — go\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n" % idx)[1]["D1"]["hash"].startswith("c"))
u_text = "# Unread\n\n## Decisions\n\n- **D1 — %s**\n  - A — go\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n" % c_title
real_c_hash = helmlib.doc_decisions(k_mod, u_text)[1]["D1"]["hash"]
assert real_c_hash.startswith("c") and len(real_c_hash) == 16, real_c_hash
(clone_repo / "docs" / "u.md").write_text(u_text)
subprocess.run(G + ["-C", str(clone_repo), "add", "-A"], check=True)
subprocess.run(G + ["-C", str(clone_repo), "commit", "-q", "-m", "doc"], check=True)
subprocess.run(G + ["-C", str(clone_repo), "push", "-q", "-u", "origin", br_s3], check=True)
subprocess.run(G + ["-C", str(clone_repo), "checkout", "-q", "main"], check=True)
c_unread = {"column": own, "kind": "ask", "repo": "demo", "branch": br_s3, "rel": "docs/u.md", "item": "D1",
            "key": "demo@%s:docs/u.md#D1" % br_s3, "title": c_title}
c_unread["hash"] = h.card_hash(c_unread)
assert c_unread["hash"].startswith("k") and len(c_unread["hash"]) == 16, c_unread
q_env = work / "q-empty.sh"
q_env.write_text("#!/usr/bin/env bash\nprintf '%s\\n' '{\"entries\":[],\"unreadable\":false,\"why\":[],\"bad_stores\":[]}'\n")
q_env.chmod(0o755)
os.environ["ASK_DISPATCH_QUEUE"] = str(q_env)
real_tops = helmlib.repo_tops
helmlib.repo_tops = lambda: {"demo": [clone_repo]}
try:
    h.append_local_action({"v": 1, "id": "ev-nohash", "kind": "answer", "key": c_unread["key"], "hash": c_unread["hash"], "text": "A", "road": "board (signed)"}, root)
    rc_nh = h.act_drain(root=root)["receipts"]["ev-nohash"]
    assert rc_nh["state"] == "refused" and rc_nh["why"].startswith("no item hash"), rc_nh
    h.append_local_action({"v": 1, "id": "ev-lat-s3", "kind": "snooze", "key": c_unread["key"], "hash": c_unread["hash"], "road": "board (signed)"}, root)
    h.act_drain(root=root)
    q_u, lat_u = h.decide_queue([c_unread], h.read_later())
    assert len(q_u["docs"]) == 1 and q_u["docs"][0]["open"] == 0 and q_u["docs"][0]["items"] == [c_unread["key"]] and len(lat_u) == 1 and lat_u[0]["key"] == c_unread["key"] and lat_u[0]["repo"] == "demo", (q_u, lat_u)
    # 2-item doc with snoozed D1 (waits + irreversible) and open D2: items keeps D1+D2 while open/waits/oneway/oldest count D2 only
    c_d1 = {"column": own, "kind": "ask", "repo": "demo", "branch": br_s3, "rel": "docs/two.md", "item": "D1", "line": 5,
            "key": "demo@%s:docs/two.md#D1" % br_s3, "title": "Cond", "hash": "h-two1", "step_waits": ["S2"], "reversible": "no", "updated": 100}
    c_d2 = {"column": own, "kind": "ask", "repo": "demo", "branch": br_s3, "rel": "docs/two.md", "item": "D2", "line": 20,
            "key": "demo@%s:docs/two.md#D2" % br_s3, "title": "Safe", "hash": "h-two2", "reversible": "yes", "updated": 250}
    q_two, lat_two = h.decide_queue([c_d1, c_d2], [{"key": c_d1["key"], "hash": "h-two1", "kind": "snooze", "until": None, "at": "t"}])
    assert len(lat_two) == 1 and q_two["docs"][0]["items"] == [c_d1["key"], c_d2["key"]] and q_two["docs"][0]["open"] == 1 and q_two["docs"][0]["why"] == "oldest first" and q_two["docs"][0]["rank"] == 2, q_two
    # Real 16-hex c-prefixed item_hash drains and pushes cleanly
    h.append_local_action({"v": 1, "id": "ev-chash", "kind": "answer", "key": c_unread["key"], "hash": real_c_hash, "text": "A — go", "road": "board (signed)"}, root)
    rc_ch = h.act_drain(root=root)["receipts"]["ev-chash"]
    assert rc_ch["state"] == "pushed", rc_ch
finally:
    helmlib.repo_tops = real_tops

# 2. skippers_view: health order, lease ring, asks, updates, scrub, K6/confidential fencing (including folder globs), board_sig
at = 1762110000.0
real_gu, real_g = helmlib.guard_unread, helmlib.guarded
real_common = helmlib._common
real_common_inst = real_common()
# Verify _repo_fenced against real common.fenced_scopes on unlisted nested checkouts under folder globs (clients/*)
proj_gl = Path(real_common_inst.PROJECTS).expanduser() / "clients" / "acme"
reg_gl = {"repos": {}, "scopes": {"sealed": {"confidential": True, "repos": ["clients/*"]}}}
conf_gl = real_common_inst.confidential_scopes(reg=reg_gl)
assert h._repo_fenced(h.repo_name(str(proj_gl)), real_common_inst, conf_gl, str(proj_gl), reg=reg_gl) is True
assert h._repo_fenced("acme", real_common_inst, conf_gl, "clients/acme", reg=reg_gl) is True
assert h._repo_fenced("beta", real_common_inst, conf_gl, str(Path(real_common_inst.PROJECTS).expanduser() / "beta"), reg=reg_gl) is False

class _FakeCommon:
    LOG_DIR = work / "logs"
    def __getattr__(self, n):
        return getattr(real_common_inst, n)
    def config_lines(self, k):
        return ["America/Los_Angeles"] if k == "helm/time-zone" else real_common_inst.config_lines(k)
    def read_registry(self):
        return ({"repos": {}, "scopes": {"confsc": {"confidential": True, "repos": ["confrepo", "clients/*"]}}}, False)
    def confidential_scopes(self, reg=None):
        return {"confsc": {"confidential": True, "repos": ["confrepo", "clients/*"]}}
    def scope_of_repo(self, name, reg=None):
        return ("confsc", {}) if name in ("confrepo", "confsc") else real_common_inst.scope_of_repo(name, reg=reg)
    def autofinished(self, gitdir):
        return [{"outcome": "launched", "ts": dt.datetime.fromtimestamp(at - 1800, dt.timezone.utc).isoformat(),
                 "branch": "claude/laptop/2026-11-02-loose", "detail": "launched branch"}]
    def autofinished_phrase(self, e):
        return "launched branch"
fake_common = _FakeCommon()
helmlib._common = lambda: fake_common
helmlib.guarded = lambda r, **kw: any(x in str(r) for x in ("hush", "guarded"))

real_sk = (skipperlib.scopes_here, skipperlib.wont_start_stalls, skipperlib.scope_repos, skipperlib.read_record,
           skipperlib.record_alive, skipperlib.deaf, skipperlib.context_of, skipperlib.registry_of, skipperlib.pid_alive,
           skipperlib.starts, leaselib.leases, helmlib.events, helmlib.task_mode)
try:
    skipperlib.scopes_here = lambda: ["beta", "gamma", "delta", "eps", "confsc", "hushscope"]
    skipperlib.wont_start_stalls = lambda here: [
        ("alpha", [{"why": "failed in /srv/acct-a/wt"}], {}),
        ("hushwont", [{"why": "guarded"}], {"guarded": True}),
    ]
    skipperlib.scope_repos = lambda sc: (sc, [sc])
    recs = {
        "beta": {"host": "testhost", "account": "/srv/acct-a/.acct-a", "session": "s-beta", "started": at - 7500, "gen": 4},
        "gamma": {"host": "testhost", "account": "acct-b", "session": "s-gamma", "started": at - 26000, "gen": 2},
        "delta": {"host": "testhost", "account": "acct-c", "session": "s-delta", "started": at - 1800, "gen": 1},
        "eps": {"host": "testhost", "account": "acct-d", "session": "s-eps", "started": at - 600, "gen": 3},
        "confsc": {"host": "testhost", "account": "acct-a", "session": "s-conf", "started": at - 600, "gen": 1},
        "hushscope": {"host": "testhost", "account": "acct-a", "session": "s-hush", "started": at - 600, "gen": 1},
    }
    skipperlib.read_record = lambda sc, here: recs.get(sc)
    skipperlib.record_alive = lambda rec: bool(rec and rec.get("session"))
    leaselib.leases = lambda: [
        ("p-beta", {"scope": "beta", "holder": "skipper", "session": "s-beta", "until": at + 480, "gen": 4}),
        ("p-secret-gl", {"scope": "beta", "holder": "skipper", "session": "s-beta", "until": at + 480, "gen": 4}),
        ("p-gamma", {"scope": "gamma", "holder": "skipper", "session": "s-gamma", "until": at + 720, "gen": 2}),
        ("p-delta", {"scope": "delta", "holder": "skipper", "session": "s-delta", "until": at + 600, "gen": 1}),
        ("p-eps", {"scope": "eps", "holder": "skipper", "session": "s-eps", "until": at + 840, "gen": 3}),
    ]
    skipperlib.deaf = lambda pid, l, t: "deaf on /srv/acct-a/deaf" if pid == "p-beta" else None
    skipperlib.context_of = lambda s: {"s-beta": 90000, "s-gamma": skipperlib.ROTATE_CONTEXT + 5000, "s-delta": 30000, "s-eps": 20000, "s-typed": 42000, "s-typed-2": 38000}.get(s)
    skipperlib.registry_of = lambda s: (
        {"status": "idle", "statusUpdatedAt": (at - skipperlib.QUIET_FOR - 120) * 1000, "pid": 1} if s == "s-delta"
        else {"status": "running", "pid": 1, "name": "conf-typed", "cwd": "/srv/projects/confrepo"} if s == "s-typed-conf"
        else {"status": "running", "pid": 1, "name": "gl-typed", "cwd": str(proj_gl)} if s == "s-typed-gl"
        else {"status": "running", "pid": 1, "name": "typed-watch", "cwd": "/srv/projects/eps"}
    )
    skipperlib.pid_alive = lambda pid: True
    skipperlib.starts = lambda sc, here: [{"t": at - 300, "event": "launched"}, {"t": at - 60, "event": "refused", "why": "in /srv/acct-a/x"}] if sc == "alpha" else [{"t": at - 500, "event": "launched"}]
    helmlib.events = lambda pid: [
        {"t": at - 10, "lease": "renewed"},
        {"t": at - 40, "task": "s1", "progress": "running suite in /srv/acct-a/run"},
        {"t": at - 90, "ask": "docs/b.md#D1", "escalated": True, "summary": "Pick road?", "recommended": "A"},
        {"t": at - 120, "answered": "docs/b.md#D2", "from": "skipper (yolo)"},
    ] if pid == "p-beta" else []
    helmlib.task_mode = lambda pid, task, repo: ("default", "")
    states = [
        {"id": "p-beta", "topic": "Beta ship", "repo": "beta", "tasks": [
            {"id": "s0", "title": "Step 0", "status": "done", "built_at": at - 400, "cost": 1.25, "updated": at - 400, "branch": "claude/laptop/2026-11-02-b0"},
            {"id": "s1", "title": "Step 1", "status": "running", "cost": 0.75, "updated": at - 50, "branch": "claude/laptop/2026-11-02-b1",
             "asks": [{"open": True, "ref": "docs/b.md#D1", "escalated": True, "relayed_at": at - 90},
                      {"open": True, "ref": "docs/m.md#D1", "escalated": True, "relayed_at": at - 80}]},
            {"id": "s2", "title": "Step 2", "status": "relayed", "branch": "",
             "asks": [{"open": True, "ref": "docs/r.md#D2", "relayed_at": at - 70}]},
        ]},
        {"id": "p-secret-gl", "topic": "Client ship", "repo": str(proj_gl), "tasks": [
            {"id": "s1", "title": "Client ask", "status": "running", "branch": "claude/laptop/2026-11-02-gl",
             "asks": [{"open": True, "ref": "docs/c.md#D1", "escalated": True}]}
        ]},
    ]
    sk_records = [
        {"id": "sk-typed", "topic": "Typed", "repo": None, "skipper_record": True, "manager": {"session": "s-typed"},
         "tasks": [{"id": "t1", "title": "Loose task", "repo": "eps", "status": "running", "progress": "probing", "cost": 0.5, "updated": at - 30},
                   {"id": "t2", "title": "Older word", "repo": "eps", "status": "running", "progress": "made later, said earlier", "updated": at - 2 * 86400}]},
        {"id": "sk-typed-2", "topic": "Typed 2", "repo": None, "skipper_record": True, "manager": {"session": "s-typed-2"},
         "tasks": [{"id": "t1", "title": "Second loose", "repo": "eps", "status": "running", "progress": "checking", "cost": 0.2, "updated": at - 20}]},
        {"id": "sk-typed-c", "topic": "Secret typed", "repo": None, "skipper_record": True, "manager": {"session": "s-typed-conf"},
         "tasks": [{"id": "t1", "title": "Secret task", "repo": "confrepo", "status": "running", "progress": "probing", "cost": 0.5, "updated": at - 30}]},
        {"id": "sk-typed-gl", "topic": "Glob typed", "repo": None, "skipper_record": True, "manager": {"session": "s-typed-gl"},
         "tasks": [{"id": "t1", "title": "Glob task", "repo": str(proj_gl), "status": "running", "progress": "probing", "cost": 0.5, "updated": at - 30}]},
    ]
    ask_card = {"column": own, "kind": "ask", "plan_id": "p-beta", "ref": "docs/b.md#D1", "repo": "beta",
                "branch": "claude/laptop/2026-11-02-b1", "rel": "docs/b.md", "item": "D1", "title": "Pick road?"}
    ask_old = {"column": own, "kind": "ask", "plan_id": "p-beta", "ref": "docs/m.md#D1", "repo": "beta",
               "branch": "claude/laptop/2026-11-02-b1", "rel": "docs/m.md", "item": "D1", "title": "Old branch ask?"}
    ask_rel = {"column": "Parked / Relayed", "kind": "ask", "plan_id": "p-beta", "task": "s2", "ref": "docs/r.md#D2",
               "repo": "beta", "branch": "", "rel": "docs/r.md", "item": "D2", "title": "Relayed branchless?", "key": "ask:p-beta/s2#D2"}
    ask_gl = {"column": own, "kind": "ask", "plan_id": "p-secret-gl", "ref": "docs/c.md#D1", "repo": "acme",
              "branch": "claude/laptop/2026-11-02-gl", "rel": "docs/c.md", "item": "D1", "title": "Secret client ask"}
    polled = [
        {"key": "beta@claude/laptop/2026-11-02-b1:docs/b.md#D1", "repo": "beta", "branch": "claude/laptop/2026-11-02-b1",
         "rel": "docs/b.md", "item": "D1", "options": [["A", "one"], ["B", "two"]], "tier": ["safe", ""], "rec": "A",
         "recommended": "A", "reversible": "yes", "hash": "h-b1", "worktree": "wt", "line": 8},
        {"key": "beta@claude/laptop/2026-11-02-newer:docs/m.md#D1", "repo": "beta", "branch": "claude/laptop/2026-11-02-newer",
         "rel": "docs/m.md", "item": "D1", "options": [["B", "newer"]], "hash": "h-wrong-newer", "worktree": "wt-newer", "line": 99},
    ]
    sk_out = h.skippers_view(states, sk_records, [ask_card, ask_old, ask_rel, ask_gl], polled, at)
    assert [x["scope"] for x in sk_out] == ["alpha", "beta", "gamma", "delta", "eps", "typed-watch", "typed-watch"], [x["scope"] for x in sk_out]
    assert [x["id"] for x in sk_out[-2:]] == ["typed:s-typed", "typed:s-typed-2"], sk_out[-2:]
    assert [x["health"] for x in sk_out] == ["wontstart", "deaf", "context", "quiet", "live", "live", "live"], [x["health"] for x in sk_out]
    assert [u[1].split(":")[0] for u in sk_out[-2]["updates"]] == ["Loose task", "Older word"] and re.match(r"[A-Z][a-z]{2} \d+$", sk_out[-2]["updates"][1][0]), sk_out[-2]["updates"]
    b_sk = sk_out[1]
    assert b_sk["login"] == "acct-a" and b_sk["lease"] == [8, 15] and b_sk["gen"] == 4 and b_sk["mode"] == "auto", b_sk
    by_ak = {a["key"]: a for a in b_sk["asks"]}
    assert by_ak["beta@claude/laptop/2026-11-02-b1:docs/b.md#D1"]["hash"] == "h-b1" and by_ak["beta@claude/laptop/2026-11-02-b1:docs/b.md#D1"]["answerable"] is True
    # Old-branch ask never mixes poll_by_item fields from a newer branch; branchless relayed ask is marked answerable=False
    assert by_ak["beta@claude/laptop/2026-11-02-b1:docs/m.md#D1"].get("hash") != "h-wrong-newer" and by_ak["beta@claude/laptop/2026-11-02-b1:docs/m.md#D1"].get("line") != 99, by_ak
    assert by_ak["ask:p-beta/s2#D2"]["answerable"] is False, by_ak["ask:p-beta/s2#D2"]
    assert not any("renewed" in u[1] for u in b_sk["updates"]), b_sk["updates"]
    dumped = json.dumps(sk_out)
    assert "/srv/acct-a" not in dumped and "confsc" not in dumped and "conf-typed" not in dumped and "acme" not in dumped and "Secret client" not in dumped and "hush" not in dumped, dumped
    # a mixed ship: the public copy salts a guarded task's id, so its raw events (progress, relayed ask) and an event
    # of a guarded repo never reach Skippers' updates; the open task's still do (S6's landing review)
    ev_open = helmlib.events
    helmlib.events = lambda pid: ev_open(pid) + ([
        {"t": at - 20, "task": "tax-return", "progress": "filed the return for the client"},
        {"t": at - 25, "task": "tax-return", "ask": "docs/secret-plan.md#D1"},
        {"t": at - 30, "repo": "hushrepo", "progress": "sealed words"},
    ] if pid == "p-beta" else [])
    mixed = json.loads(json.dumps(states))
    mixed[0]["tasks"].append({"id": "guarded-a8046ecb", "title": "guarded", "status": "running", "guarded": True})
    upd_m = json.dumps(h.skippers_view(mixed, sk_records, [ask_card, ask_old, ask_rel, ask_gl], polled, at)[1]["updates"])
    helmlib.events = ev_open
    assert "tax-return" not in upd_m and "secret-plan" not in upd_m and "sealed" not in upd_m and "running suite" in upd_m, upd_m
    # deaf() reads the private state: a guarded task's ask ref never reaches the card's why, an open public one does,
    # and a torn ship reads as not deaf rather than costing the view (S6's landing review, round 2)
    deaf_open = skipperlib.deaf
    whys = []
    for line in ("p-beta docs/tax-return-plan.md#D1 unanswered 60m, the session idle",
                 "p-beta docs/b.md#D1 unanswered 61m, the session idle"):
        skipperlib.deaf = lambda pid, l, t, line=line: line if pid == "p-beta" else None
        whys.append(next(x for x in h.skippers_view(mixed, sk_records, [ask_card, ask_old, ask_rel, ask_gl], polled, at) if x["scope"] == "beta")["why"])
    def torn(pid, l, t):
        raise TypeError("'>' not supported")
    skipperlib.deaf = torn
    torn_h = next(x for x in h.skippers_view(mixed, sk_records, [ask_card, ask_old, ask_rel, ask_gl], polled, at) if x["scope"] == "beta")["health"]
    skipperlib.deaf = deaf_open
    assert whys == ["p-beta a question unanswered 60m, the session idle", "p-beta docs/b.md#D1 unanswered 61m, the session idle"] and torn_h != "deaf", (whys, torn_h)
    # no zone name: naive local times (None), never a fixed offset that a clock change would shift (round 3)
    bt_open = h.board_tz
    h.board_tz = lambda: None
    tz_none = h._tz_info()
    h.board_tz = bt_open
    assert tz_none is None and len(h.reports_view([], at, empty=True)) == 7, tz_none
    pub_rc = h.public_receipts({"r1": {"id": "r1", "kind": "hail", "key": "skipper:beta", "state": "delivered"},
                                "r2": {"id": "r2", "kind": "hail", "key": "skipper:confsc", "state": "delivered"}})
    assert list(pub_rc) == ["r1"], pub_rc

    # guard_unread fails closed
    helmlib.guard_unread = lambda *a, **kw: True
    assert h.skippers_view(states, sk_records, [ask_card], polled, at) == []
    helmlib.guard_unread = real_gu

    # board_sig ignores ticking lease minutes, context, age, and update HH:MM; changes on health, gen, or id
    st_sig1 = {"columns": [], "header": {}, "skippers": sk_out, "days": []}
    sk_tick = json.loads(json.dumps(sk_out))
    sk_tick[1]["lease"] = [3, 15]; sk_tick[1]["ctx"] = [140, 180]; sk_tick[1]["age"] = "3h 10m"; sk_tick[1]["updates"][0][0] = "23:59"
    assert h.board_sig(st_sig1) == h.board_sig({"columns": [], "header": {}, "skippers": sk_tick, "days": []})
    sk_tick[1]["health"] = "live"
    assert h.board_sig(st_sig1) != h.board_sig({"columns": [], "header": {}, "skippers": sk_tick, "days": []})

    # 3. reports_view: 07:00-to-07:00 window cut, landed PRs + autofinished (strict per-repo branch_map), finished + ships_done,
    #    drained/non-retry newest-first actions.jsonl ahead of attention & events.jsonl, custom skipper from -> auto, fencing
    tz_la = zoneinfo.ZoneInfo("America/Los_Angeles")
    at_14 = dt.datetime(2026, 11, 2, 14, 0, 0, tzinfo=tz_la).timestamp()
    at_0650 = dt.datetime(2026, 11, 2, 6, 50, 0, tzinfo=tz_la).timestamp()   # before 07:00 -> belongs to Nov 1 window!
    at_0710 = dt.datetime(2026, 11, 2, 7, 10, 0, tzinfo=tz_la).timestamp()   # after 07:00 -> belongs to Nov 2 window!
    assert h.reports_view({}, at_0650)[-1]["date"] == "2026-11-01"
    assert h.reports_view({}, at_14)[-1]["date"] == "2026-11-02"

    proj_root = work / "projects-r"
    (proj_root / "beta" / ".git" / "claude" / "autofinished").mkdir(parents=True, exist_ok=True)
    (proj_root / "gamma").mkdir(parents=True, exist_ok=True)
    (proj_root / "confrepo" / ".git" / "claude" / "autofinished").mkdir(parents=True, exist_ok=True)
    os.environ["PLAN_PROJECTS_ROOT"] = str(proj_root)
    att_dir = work / "att"; att_dir.mkdir(parents=True, exist_ok=True)
    (att_dir / "2026-11.jsonl").write_text(
        json.dumps({"event": "Relay", "ts": dt.datetime.fromtimestamp(at_0710, dt.timezone.utc).isoformat(),
                    "cwd": str(proj_root / "beta"), "type": "auto", "detail": "docs/r.md#D3 — B (dnd)"}) + "\n" +
        json.dumps({"event": "Relay", "ts": dt.datetime.fromtimestamp(at_0710, dt.timezone.utc).isoformat(),
                    "cwd": str(proj_root / "confrepo"), "type": "auto", "detail": "docs/secret.md#D1 — A"}) + "\n"
    )
    os.environ["ATTENTION_LOG_DIR"] = str(att_dir)
    act_f = work / "r-actions.jsonl"
    act_f.write_text(
        json.dumps({"id": "ra-1", "kind": "answer", "key": "beta@claude/x:docs/act.md#D1", "text": "A — old", "at": at_0650}) + "\n" +
        json.dumps({"id": "ra-1b", "kind": "answer", "key": "beta@claude/x:docs/act.md#D1", "text": "C — newer", "at": at_0650}) + "\n" +
        json.dumps({"id": "ra-undr", "kind": "answer", "key": "beta@claude/x:docs/act.md#D4", "text": "A", "at": at_0650}) + "\n" +
        json.dumps({"id": "ra-rty", "kind": "answer", "key": "beta@claude/x:docs/act.md#D5", "text": "B", "at": at_0650}) + "\n" +
        json.dumps({"id": "ra-ov", "kind": "answer", "key": "beta@claude/x:docs/ev.md#D9", "text": "B — overruled", "at": at_0710}) + "\n" +
        json.dumps({"id": "ra-conf", "kind": "answer", "key": "confrepo@claude/x:docs/sec.md#D1", "text": "B", "at": at_0710}) + "\n"
    )
    h.board_state_file().write_text(json.dumps({
        "drained": {"ra-1": at_0650, "ra-1b": at_0650, "ra-ov": at_0710, "ra-conf": at_0710},
        "receipts": {
            "ra-1": {"id": "ra-1", "state": "pushed"},
            "ra-1b": {"id": "ra-1b", "state": "pushed"},
            "ra-rty": {"id": "ra-rty", "state": "retry"},
            "ra-ov": {"id": "ra-ov", "state": "pushed"},
            "ra-conf": {"id": "ra-conf", "state": "pushed"},
        },
        "later": [],
    }))
    os.environ["HELM_ACTIONS_FILE"] = str(act_f)
    real_lp, real_st = helmlib.list_plans, helmlib.state
    helmlib.list_plans = lambda: ["p-done", "sk-1", "p-conf"]
    p_map = {
        "p-done": {"id": "p-done", "topic": "Done ship", "repo": "beta", "tasks": [
            {"id": "s1", "title": "Build all", "status": "done", "built_at": at_0710, "updated": at_0710, "cost": 2.5, "branch": "claude/laptop/2026-11-02-d1"}
        ]},
        "sk-1": {"id": "sk-1", "topic": "Skipper", "repo": "beta", "skipper_record": True, "tasks": [
            {"id": "t1", "title": "Loose", "status": "done", "updated": at_0710, "cost": 0.75}
        ]},
        "p-conf": {"id": "p-conf", "topic": "Secret ship", "repo": "confrepo", "tasks": [
            {"id": "s1", "title": "Secret", "status": "done", "built_at": at_0710, "updated": at_0710, "cost": 9.0}
        ]},
    }
    helmlib.state = lambda pid, _at=None: p_map[pid]
    helmlib.events = lambda pid: [
        {"t": at_0710, "answered": "docs/ev.md#D2", "from": "skipper (yolo)"},
        {"t": at_0710 - 5, "ask": "docs/ev.md#D9", "summary": "Overruled?", "recommended": "A"},
        {"t": at_0710, "answered": "docs/ev.md#D9", "from": "skipper"},
        {"t": at_0710, "answered": "/srv/acct-a/My Repo/docs/x.md#D8", "from": "steer-beta"},
    ] if pid == "p-done" else []
    helmlib.repo_tops = lambda: {"alpha": [proj_root / "alpha"], "beta": [proj_root / "beta"], "gamma": [proj_root / "gamma"], "confrepo": [proj_root / "confrepo"], "acme": [proj_gl]}
    fake_common.autofinished = lambda gitdir: [{"outcome": "launched", "ts": dt.datetime.fromtimestamp(at_0710, dt.timezone.utc).isoformat(),
                                                "branch": "claude/laptop/2026-11-02-loose", "detail": "launched branch"}]
    prs_in = {   # alpha: a clone of beta's repo read before it, whose name no ship knows
        str(proj_root / "alpha"): [
            {"number": 77, "state": "MERGED", "mergedAt": dt.datetime.fromtimestamp(at_0710, dt.timezone.utc).isoformat(),
             "headRefName": "claude/laptop/2026-11-02-d1", "title": "Ship it", "url": "https://example.invalid/pr/77"},
        ],
        str(proj_root / "beta"): [
            {"number": 77, "state": "MERGED", "mergedAt": dt.datetime.fromtimestamp(at_0710, dt.timezone.utc).isoformat(),
             "headRefName": "claude/laptop/2026-11-02-d1", "title": "Ship it", "url": "https://example.invalid/pr/77"},
            {"number": 78, "state": "MERGED", "mergedAt": dt.datetime.fromtimestamp(at_0650, dt.timezone.utc).isoformat(),
             "headRefName": "claude/other", "title": "Early morning", "url": "https://example.invalid/pr/78"},
        ],
        str(proj_root / "gamma"): [
            {"number": 99, "state": "MERGED", "mergedAt": dt.datetime.fromtimestamp(at_0710, dt.timezone.utc).isoformat(),
             "headRefName": "claude/laptop/2026-11-02-d1", "title": "Same branch in gamma", "url": "https://example.invalid/pr/99"},
            {"number": 77, "state": "MERGED", "mergedAt": dt.datetime.fromtimestamp(at_0710, dt.timezone.utc).isoformat(),
             "headRefName": "claude/laptop/2026-11-02-d1", "title": "Ship it", "url": "https://example.invalid/pr/77"},   # a second clone of beta's repo
        ],
        str(proj_gl): [
            {"number": 105, "state": "MERGED", "mergedAt": dt.datetime.fromtimestamp(at_0710, dt.timezone.utc).isoformat(),
             "headRefName": "claude/laptop/2026-11-02-gl", "title": "Secret client PR", "url": "https://example.invalid/pr/105"},
        ],
    }
    days_out = h.reports_view(prs_in, at_14)
    assert len(days_out) == 7 and days_out[-1]["date"] == "2026-11-02" and days_out[-2]["date"] == "2026-11-01"
    # 06:50 landed & superseded action went to Nov 1 (days_out[-2]); undrained & retry ignored; C — newer beat A — old
    assert [x["what"] for x in days_out[-2]["landed"]] == ["#78"], days_out[-2]["landed"]
    assert [(x["d"], x["who"], x["pick"], x["text"]) for x in days_out[-2]["events"]] == [("1", "you", "C", "C — newer")], days_out[-2]["events"]
    tdy = days_out[-1]
    assert sorted(x["what"] for x in tdy["landed"]) == ["#77", "#99", "loose"], tdy["landed"]
    assert next(x for x in tdy["landed"] if x["what"] == "#77")["ship"] == "p-done"
    clipped = h.helmlib.clip("A long title of a design that says what it decides (design, 2026-12-03)", 64)
    assert clipped.endswith(" …") and len(clipped) <= 64 and "202" not in clipped, clipped
    assert h.helmlib.clip("short", 60) == "short" and h.helmlib.clip(None, 60) == "" and len(h.helmlib.clip("x" * 90, 60)) <= 60
    assert h._stamp(at_0710, at_14, h._tz_info()) == h._hhmm(at_0710, h._tz_info()) and h._stamp(at_0710 - 86400, at_14, h._tz_info()) == "Nov 1"
    # board-pass-load: a skipper record's run silent past stall_days() is a header count, no card; a ship's own task,
    # an ended run and a younger silent one keep theirs
    sk_old = {"kind": "task", "plan_id": "sk1", "status": "running", "updated": at_14 - 9 * 86400}
    sk_young, sk_done, ship_old = dict(sk_old, updated=at_14 - 2 * 86400), dict(sk_old, status="done"), dict(sk_old, plan_id="ship1")
    sk_wait = dict(sk_old, status="waiting")   # an old wait on the owner is no dead run: its card stays in his column
    kept_r, n_old, oldest_r = h.old_runs([sk_old, sk_young, sk_done, ship_old, sk_wait], {"sk1"}, at_14)
    assert (n_old, oldest_r, kept_r) == (1, sk_old["updated"], [sk_young, sk_done, ship_old, sk_wait]), (n_old, kept_r)
    assert h.silent_run(sk_old, at_14) and not h.silent_run(sk_young, at_14) and not h.silent_run(sk_wait, at_14)
    # board-pass-load: landed_on_main's answers kept across passes; a landed tip stays landed for LANDED_YES_S, a "not
    # landed" holds for LANDED_NOT_S, and the file keeps what the last pass asked
    import shutil as _sh, tempfile as _tf
    lc, real_cr = Path(_tf.mkdtemp(prefix="landed-")), h.cache_root
    h.cache_root = lambda: lc
    try:
        h._LANDED.clear()
        assert h._landed_kept("t1", "m1") is None
        h._landed_keep("t1", "m1", "every changed file identical on main")
        h._landed_keep("t2", "m1", None)
        h.landed_save(); h._LANDED.clear()
        assert h._landed_kept("t1", "m2") == "every changed file identical on main"
        assert h._landed_kept("t2", "m1") == "" and h._landed_kept("t2", "m2") == "", "a not-landed stands its hour"
        h._LANDED["kept"]["t2"]["at"] -= 2 * h.LANDED_NOT_S
        assert h._landed_kept("t2", "m1") is None, "past its hour it is proved again, at any main (a timed-out read)"
        h._landed_keep("t2", "m1", None)
        h.landed_save(); h._LANDED.clear()
        assert set(json.loads((lc / "landed-proofs.json").read_text())) == {"t1", "t2"}
        h._landed_kept("t1", "m3"); h.landed_save(); h._LANDED.clear()
        assert set(json.loads((lc / "landed-proofs.json").read_text())) == {"t1"}
        h._landed_kept("t1", "m3"); h._LANDED["kept"]["t1"]["at"] -= h.LANDED_YES_S + 1
        assert h._landed_kept("t1", "m3") is None, "a landed proof is proved again after LANDED_YES_S (main may revert)"
    finally:
        h.cache_root = real_cr
        h._LANDED.clear()
        _sh.rmtree(lc, ignore_errors=True)
    # board-pass-load: the tick's judgment kept for the board's pass in the same poll: same host and peer, young enough;
    # one that will not encode is not kept (the board judges itself)
    import stalls as _st
    kj, real_jp = Path(_tf.mkdtemp(prefix="judged-")), _st._judged_path
    _st._judged_path = lambda: kj / "stalls-judged.json"
    try:
        assert _st.kept_judged(True) is None
        assert _st.keep_judged({"stalls": [{"session": "s1"}], "launch_held": [("repo", "branch")]}, True)["stalls"] == [{"session": "s1"}]
        assert _st.kept_judged(True) == {"stalls": [{"session": "s1"}], "launch_held": [["repo", "branch"]]}
        assert _st.kept_judged(False) is None and _st.kept_judged(True, max_age=0) is None
        rec = json.loads((kj / "stalls-judged.json").read_text())
        (kj / "stalls-judged.json").write_text(json.dumps(dict(rec, poll=rec["poll"] + 1)))
        assert _st.kept_judged(True) is None, "an earlier poll's judgment is not this poll's"
        _st.keep_judged({"stalls": [{"session": "s1"}]}, True)
        _st.keep_judged({"stalls": {"not", "json"}}, True)
        assert _st.kept_judged(True) is None and not (kj / "stalls-judged.json").exists(), \
            "a judgment that will not encode removes the last: the board judges itself"
    finally:
        _st._judged_path = real_jp
        _sh.rmtree(kj, ignore_errors=True)
    # Cross-repo PR #99 on the same branch name is NOT attributed to beta's p-done
    assert next(x for x in tdy["landed"] if x["what"] == "#99")["ship"] is None, tdy["landed"]
    assert tdy["ships_done"] == 1 and len(tdy["finished"]) == 1, tdy
    assert tdy["spend"] == {"p-done": 2.5, "loose": 0.75}, tdy["spend"]
    ev_by_d = {x["d"]: x for x in tdy["events"]}
    # D9 overruled in actions.jsonl beats events.jsonl; D8 custom skipper from="steer-beta" is auto with scrubbed doc
    assert ev_by_d["9"]["who"] == "you" and ev_by_d["9"]["pick"] == "B" and "overruled" in ev_by_d["9"]["text"], ev_by_d
    assert ev_by_d["8"]["who"] == "auto" and ev_by_d["8"]["doc"] == "…", ev_by_d["8"]
    assert sorted(x["who"] for x in tdy["events"]) == ["auto", "dnd", "yolo", "you"], tdy["events"]
    dumped_r = json.dumps(days_out)
    assert "confrepo" not in dumped_r and "acme" not in dumped_r and "#105" not in dumped_r and "My Repo" not in dumped_r and "secret" not in dumped_r.lower(), dumped_r
finally:
    (skipperlib.scopes_here, skipperlib.wont_start_stalls, skipperlib.scope_repos, skipperlib.read_record,
     skipperlib.record_alive, skipperlib.deaf, skipperlib.context_of, skipperlib.registry_of, skipperlib.pid_alive,
     skipperlib.starts, leaselib.leases, helmlib.events, helmlib.task_mode) = real_sk
    helmlib._common, helmlib.guarded, helmlib.guard_unread = real_common, real_g, real_gu
    helmlib.repo_tops = real_tops
    try:
        helmlib.list_plans, helmlib.state = real_lp, real_st
    except NameError:
        pass
    h.cache_root = real_root
    os.environ.pop("HELM_ACTIONS_FILE", None)
    os.environ.pop("ATTENTION_LOG_DIR", None)

# 4. POST /action kind="open" (`code -n -g <path>:<line>`) and skipper hail 400-char pointer
wt_open = Path(os.environ["HOME"]) / "wt-open"
(wt_open / "docs").mkdir(parents=True, exist_ok=True)
subprocess.run(G + ["init", "-q", "-b", "main", str(wt_open)], check=True)
(wt_open / "docs" / "d.md").write_text("# Doc\n")
(wt_open / "docs" / "sk.md").write_text("# Skipper doc\n")
(wt_open.parent / "outside.md").write_text("secret\n")
main_only = work / "main-only"
(main_only / "docs").mkdir(parents=True, exist_ok=True)
subprocess.run(G + ["init", "-q", "-b", "main", str(main_only)], check=True)
(main_only / "docs" / "d.md").write_text("# Main doc\n")
subprocess.run(G + ["-C", str(main_only), "add", "-A"], check=True)
subprocess.run(G + ["-C", str(main_only), "commit", "-q", "-m", "main"], check=True)
code_log = work / "code-calls.jsonl"
code_stub = work / "code-stub.py"
code_stub.write_text("#!/usr/bin/env python3\nimport json, sys\nopen(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n" % str(code_log))
code_stub.chmod(0o755)
hail_log = work / "sk-hail.jsonl"
hail_stub = work / "sk-hail.py"
hail_stub.write_text("#!/usr/bin/env python3\nimport json, sys\nopen(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\nprint(json.dumps({'verdict':'delivered','road':'socket'}))\n" % str(hail_log))
hail_stub.chmod(0o755)
root_v = work / "cache-vscode"; (root_v / "overview").mkdir(parents=True, exist_ok=True)
(root_v / "overview" / "index.html").write_text("<!doctype html><html><head></head><body>ok</body></html>")
(root_v / "overview" / "state.json").write_text(json.dumps({
    "columns": [{"name": own, "cards": [
        {"key": "demo@claude/x:docs/d.md#D1", "repo": "demo", "branch": "claude/x", "rel": "docs/d.md", "worktree": "wt-open", "line": 7},
        {"key": "demo@claude/remote/2026-11-02-feat:docs/d.md#D1", "repo": "demo", "branch": "claude/remote/2026-11-02-feat", "rel": "docs/d.md", "worktree": "", "line": 42},
    ]}],
    "queue": {"docs": [
        {"key": "demo@claude/x:docs/d.md", "repo": "demo", "branch": "claude/x", "rel": "docs/d.md", "worktree": "wt-open"},
        {"key": "demo@claude/remote/2026-11-02-feat:docs/d.md", "repo": "demo", "branch": "claude/remote/2026-11-02-feat", "rel": "docs/d.md", "worktree": ""},
        {"key": "demo@claude/y:../../outside.md", "repo": "demo", "branch": "claude/y", "rel": "../../outside.md", "worktree": "wt-open"},
        {"key": "hush@claude/z:docs/d.md", "repo": "hush", "branch": "claude/z", "rel": "docs/d.md", "worktree": "wt-open"},
    ]},
    "skippers": [{"scope": "beta", "asks": [
        {"key": "demo@claude/sk:docs/sk.md#D2", "doc": "demo@claude/sk:docs/sk.md", "repo": "demo", "branch": "claude/sk", "rel": "docs/sk.md", "worktree": "wt-open", "line": 12}
    ]}],
}))
real_fresh = h.act_drain_fresh
h.act_drain_fresh = lambda rp, timeout=900, verified=(): h.act_drain(root=rp, verified=set(verified))
helmlib.guarded = lambda r, **kw: "hush" in str(r)
helmlib.repo_tops = lambda: {"demo": [main_only]}
os.environ["HELM_CODE"] = str(code_stub)
os.environ["HELM_HAIL"] = str(hail_stub)
H_v, tok_v, _ = h._serve_handler(root_v, 43211, token="tk-s6")
def post_v(actions):
    body = json.dumps({"actions": actions}).encode("utf-8")
    req = H_v.__new__(H_v); req.path = "/action"; req.command = "POST"
    req.headers = {"Origin": "http://127.0.0.1:43211", "X-Helm-Token": tok_v, "Content-Length": str(len(body))}
    req.rfile = io.BytesIO(body); req.wfile = io.BytesIO(); st_c = [None]
    req.send_response = lambda c, *_: st_c.__setitem__(0, c); req.send_header = lambda *_: None; req.end_headers = lambda: None
    req.do_POST()
    return st_c[0], json.loads(req.wfile.getvalue().decode("utf-8"))
try:
    code_p, res_p = post_v([
        {"v": 1, "id": "op-doc", "kind": "open", "key": "demo@claude/x:docs/d.md"},
        {"v": 1, "id": "op-line", "kind": "open", "key": "demo@claude/x:docs/d.md#D1"},
        {"v": 1, "id": "op-sk", "kind": "open", "key": "demo@claude/sk:docs/sk.md#D2"},
        {"v": 1, "id": "op-skdoc", "kind": "open", "key": "demo@claude/sk:docs/sk.md"},
        {"v": 1, "id": "op-uncheckout", "kind": "open", "key": "demo@claude/remote/2026-11-02-feat:docs/d.md#D1"},
        {"v": 1, "id": "op-trav", "kind": "open", "key": "demo@claude/y:../../outside.md"},
        {"v": 1, "id": "op-guard", "kind": "open", "key": "hush@claude/z:docs/d.md"},
        {"v": 1, "id": "op-miss", "kind": "open", "key": "demo@claude/x:docs/nope.md"},
        {"v": 1, "id": "hl-sk", "kind": "hail", "key": "skipper:beta", "session": "sess-beta-1", "text": "Check S3\nbefore 04:00"},
    ])
    assert code_p == 200 and res_p["ok"] is True, res_p
    rc_v = res_p["receipts"]
    assert rc_v["op-doc"]["state"] == "opened" and rc_v["op-line"]["state"] == "opened" and rc_v["op-sk"]["state"] == "opened" and rc_v["op-skdoc"]["state"] == "opened", rc_v
    assert rc_v["op-uncheckout"]["state"] == "refused" and "not checked out" in rc_v["op-uncheckout"]["why"], rc_v["op-uncheckout"]
    assert rc_v["op-trav"]["state"] == "refused" and rc_v["op-miss"]["state"] == "refused" and "op-guard" not in rc_v, rc_v
    assert h.read_board_state(root_v)["receipts"]["op-guard"]["state"] == "refused"
    assert rc_v["hl-sk"]["state"] == "delivered", rc_v["hl-sk"]
    # unsigned (non-local) open action is refused and never runs code; room hail labels unverified pointer; /doc renders skipper ask doc
    bs_u = h.read_board_state(root_v)
    h._open_vscode(root_v, {"id": "op-room", "kind": "open", "key": "demo@claude/x:docs/d.md"}, bs_u, time.time(), signed=False)
    assert bs_u["receipts"]["op-room"]["state"] == "refused" and "local board only" in bs_u["receipts"]["op-room"]["why"]
    h._drain_hail({"id": "hl-room", "kind": "hail", "key": "skipper:beta", "session": "sess-beta-1", "text": "Room note"}, bs_u, time.time(), True, verified=False)
    df_code, df_html = h.doc_fragment(root_v, "k=demo%40claude%2Fsk%3Adocs%2Fsk.md&theme=dark")
    assert df_code == 200 and "Skipper doc" in df_html, (df_code, df_html[:120])
    t_wait = time.time() + 5.0
    while (not code_log.is_file() or len(code_log.read_text().splitlines()) < 4) and time.time() < t_wait:
        time.sleep(0.05)
    calls_v = [json.loads(l) for l in code_log.read_text().splitlines()]
    assert sorted(calls_v) == sorted([
        ["-n", "-g", str((wt_open / "docs" / "d.md").resolve())],
        ["-n", "-g", "%s:7" % (wt_open / "docs" / "d.md").resolve()],
        ["-n", "-g", "%s:12" % (wt_open / "docs" / "sk.md").resolve()],
        ["-n", "-g", str((wt_open / "docs" / "sk.md").resolve())],
    ]), calls_v
    hcalls = [json.loads(l) for l in hail_log.read_text().splitlines()]
    assert len(hcalls) == 2 and hcalls[0][hcalls[0].index("--text") + 1] == "Check S3 before 04:00", hcalls
    assert hcalls[1][hcalls[1].index("--text") + 1] == "(board room, unverified): Room note", hcalls
finally:
    h.act_drain_fresh = real_fresh
    helmlib.guarded = real_g
    helmlib.repo_tops = real_tops
    os.environ.pop("HELM_CODE", None)
    os.environ.pop("HELM_HAIL", None)
print("PASS")
PY
python3 "$T/s6_py.py" "$B" "$T/s6" > "$T/s6.out" 2>&1; grep -q "^PASS$" "$T/s6.out" || sed "s/^/    /" "$T/s6.out" | tail -15
check "$(tail -1 "$T/s6.out")" "PASS" \
  "S6: [helm-s4-s3s] (open_page's early return starts act_listen; unread-doc ask cards keep k<15> for snooze while answers refuse no-item-hash and c-prefixed 16-hex item_hashes push), skippers_view, reports_view (07:00 cut), K6/confidential fencing, board_sig clock immunity, POST /action open (code -n -g), and skipper hail pointer"

echo "the shell under headless Chrome: 1440, 921 in spacesheep's reserves, 720 and a true 390, both themes; the poll's reconcile"
cat > "$T/frames.py" <<'PY'
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h
k = h._keel()
chrome = k.chrome_path() if k else None
# as keel's ui.sh: a Linux runner's Chrome would judge these frames unseen; HELM_BOARD_ANY_OS=1 asks for them anyway
# (a Linux session with a Chrome of its own, KEEL_CHROME: engine-room S3 ran them so, 184 of 184 then)
if sys.platform != "darwin" and os.environ.get("HELM_BOARD_ANY_OS") != "1":
    print("SKIP the render cases run on a Mac only (keel's frames do the same; HELM_BOARD_ANY_OS=1 runs them here)")
    sys.exit(0)
if not chrome:
    print("SKIP no headless Chrome here (keel's chrome_path): the render cases are not run")
    sys.exit(0)
work = Path(sys.argv[3]); work.mkdir(parents=True, exist_ok=True)
st = json.load(open(sys.argv[2]))
page = h.board_page(st, "Helm · board")
# each frame its own storage: the frames share file:'s localStorage, and one frame's draft would light another's strip
STUB = ("window.__errs=[];window.onerror=function(m,u,l){window.__errs.push(m+' :'+l)};"
        "(function(){var m={};try{Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:function(k){return k in m?m[k]:null},"
        "setItem:function(k,v){m[k]=String(v)},removeItem:function(k){delete m[k]}}})}catch(e){}})();")
page = page.replace("<head>", "<head><script>" + STUB + "</script>", 1)
page = page.replace("</body>", "<script>" + Path(sys.argv[4]).read_text() + "</script></body>", 1)
(work / "board.html").write_text(page, encoding="utf-8")
if len(sys.argv) > 5:   # S11's G8 night and S6's views, pages of their own (frame_failure.py's harness passes none)
    g8 = h.board_page(json.load(open(sys.argv[5])), "Helm · board").replace("<head>", "<head><script>" + STUB + "</script>", 1)
    (work / "board-g8.html").write_text(g8.replace("</body>", "<script>" + Path(sys.argv[4]).read_text() + "</script></body>", 1), encoding="utf-8")
if len(sys.argv) > 6:
    s6p = h.board_page(json.load(open(sys.argv[6])), "Helm · board").replace("<head>", "<head><script>" + STUB + "</script>", 1)
    (work / "board-s6.html").write_text(s6p.replace("</body>", "<script>" + Path(sys.argv[4]).read_text() + "</script></body>", 1), encoding="utf-8")
# one shell, Decide or S6 frame per Chrome run: the frames of a run share its page's clock (the 18 s deadline below), and that
# clock runs on while they work. Four shell frames took 8 s of it on one idle Linux core; at seven times the load none of
# the four posted and one of a pair did, and the 2026-12-20 Mac nightly lost 390-light so (nightly-red-1220; seven frames in
# one run starved before, S12's check, 2026-11-04). Three Decide frames took as much, and two of them posted nothing under
# load; three S6 frames came within 3 s of the deadline. 921 is the tab bar's row at its tightest: just past the 920 px stack, inside spacesheep's reserves (?sheep=1)
groups = [[(w, th, "%d-%s" % (w, th))] for th in ("light", "dark") for w in (1440, 921, 720, 390)]
if len(sys.argv) <= 5:
    groups.append([(1440, "light", "reconcile")])
if len(sys.argv) > 5:   # S11's Decide frames, reconcile + the G8 night + round 2's, and S6's frames
    groups += [[(1440, "light", "decide")], [(720, "dark", "decide720")], [(390, "dark", "decide390")],
               [(1440, "light", "reconcile"), (1440, "light", "g8"), (1440, "light", "r2")]]
if len(sys.argv) > 6:
    groups += [[(1440, "light", "s6")], [(720, "dark", "s6-720")], [(390, "dark", "s6-390")]]
groups += [[(1440, "light", "sets"), (390, "dark", "sets390"), (390, "night", "sets-night")]]
groups += [[(w, th, "idea-%d-%s" % (w, th))] for th in ("light", "dark") for w in (1440, 390)] + [[(720, "light", "idea-720-light")]]   # 720: the save strip in rows
got, hung = [], 0   # hung: the runs in a row that never came back
for gi, runs in enumerate(groups):
    frames = "".join('<iframe style="width:%dpx;height:900px;border:0" src="%s?selftest=%s&theme=%s%s%s"></iframe>' % (
                     w, "board-g8.html" if lab == "g8" else "board-s6.html" if lab.startswith("s6") else "board.html", lab, th,
                     "&road=token" if lab.startswith(("decide", "s6")) or lab == "r2" else "", "&sheep=1" if w == 921 or lab.startswith("idea-390") else "") for w, th, lab in runs)
    labels = [lab for _, _, lab in runs]
    # the frames' deadline (18 s) stays under keel's chrome_results --virtual-time-budget=20000: past it Chrome dumps the
    # page before done() writes the reads, and every read fails as "wrote no reads"; a new frame that needs more raises both
    wrap = ('<!doctype html><meta charset="utf-8"><pre id="out"></pre>%s<script>var got = [], want = %s, end = false;'
            'function done() { if (end) return; end = true; want.forEach(function (l) { got.push({ name: l + ": posted nothing", ok: false,'
            ' got: "a script error or a frame that never loaded" }); }); document.getElementById("out").textContent = JSON.stringify(got); }'
            'addEventListener("message", function (e) { var i = e.data ? want.indexOf(e.data.board) : -1; if (i < 0) return; want.splice(i, 1);'
            ' e.data.out.forEach(function (r) { r.name = e.data.board + ": " + r.name; got.push(r); }); if (!want.length) done(); });'
            ' setTimeout(done, 18000);</script>' % (frames, json.dumps(labels)))
    try:
        reads = k.chrome_results(chrome, wrap, work, "frames%d" % gi, timeout=int(os.environ.get("HELM_BOARD_CHROME_S") or 150), flags=["--window-size=1500,1000"])
        got += reads or [{"ok": False, "name": "headless Chrome wrote no reads for " + ", ".join(labels), "got": ""}]
        hung = 0
    except Exception as e:   # keel's Stop: Chrome never returned
        # keel's ui_check reads a Chrome that never finished as skipped (no window server for this session)
        print(("SKIP " if "did not finish in" in str(e) else "FAIL ") + "headless Chrome: %s" % e)
        # Keep every earlier read: a later run's timeout cannot erase an earlier frame's failure.
        hung = hung + 1 if "did not finish in" in str(e) else 0
        if hung == 2:
            break   # one may be a slow start; after two in a row each later run would wait its 150 s too
for r in got or []:
    print(("ok   " if r["ok"] else "FAIL ") + r["name"] + ("" if r["ok"] else ": " + r["got"][:300]))
PY
cat > "$T/frame_failure.py" <<'PY'
import contextlib, io, os, runpy, sys
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
import helm_render as h
args = sys.argv[:]
def run(*answers):   # what each Chrome run gives, in order: its reads, or None and every run past the last, a hang
    left = list(answers)
    def results(*args, **kw):
        reads = left.pop(0) if left else None
        if reads is None:
            raise RuntimeError("Chrome did not finish in 1 s")
        return reads
    h._KEEL[:] = [SimpleNamespace(chrome_path=lambda: "fake-chrome", chrome_results=results)]
    h.board_page = lambda *_, **_k: "<head></head><body></body>"
    os.environ["HELM_BOARD_ANY_OS"] = "1"
    sys.argv = [args[2], args[1], args[3], args[4], args[5]]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        runpy.run_path(sys.argv[0], run_name="__main__")
    return out.getvalue()
out = run([{"ok": False, "name": "light assertion", "got": "bad layout"}])
assert "FAIL light assertion: bad layout" in out and "SKIP headless Chrome" in out, out
out = run([])
assert "FAIL headless Chrome wrote no reads for 1440-light" in out and "SKIP headless Chrome" in out, out
assert out.count("SKIP headless Chrome") == 2, out   # two hangs in a row, and no other run is started
out = run()
assert out.count("SKIP headless Chrome") == 2 and "FAIL" not in out, out
out = run(None, [{"ok": False, "name": "after a slow start", "got": "x"}], None, [{"ok": True, "name": "later", "got": ""}])
assert "FAIL after a slow start: x" in out and "ok   later" in out and out.count("SKIP headless Chrome") == 4, out
print("PASS")
PY
check "$(python3 "$T/frame_failure.py" "$B" "$T/frames.py" "$T/state.json" "$T/fake-frames" "$TD/board_selftest.js" 2>&1)" "PASS" \
  "a later Chrome timeout preserves an earlier frame's failure or missing reads; two hangs in a row stop the loop, one does not"
python3 "$T/frames.py" "$B" "$T/state.json" "$T/frames" "$TD/board_selftest.js" "$T/state-g8.json" "$T/state-s6.json" > "$T/frames.out" 2>&1 || { echo "  FAIL the browser harness exited with an error"; fails=$((fails+1)); }
sed 's/^/  /' "$T/frames.out"
n=$(grep -c '^FAIL' "$T/frames.out"); fails=$((fails+n))
grep -q '^SKIP' "$T/frames.out" || check "$(grep -c '^ok' "$T/frames.out")" "1500" \
  "every frame posted every read (97 per shell frame at 1440 and 921; 96 at 720; 90 at 390; 28 for reconcile; 64 per Decide frame; 4 for G8; 27 for round 2; 49 per S6 frame; 14 per pick-any frame; 60 per idea frame, both themes at 1440 and 390, light at 720)"

# report-truth (2026-11-25): the Reports days count every answer written into a doc in git (the owner's letter, a yolo
# take, never a fenced doc's), every step a Course doc stamps done in the window, and plumb's usage rows for spend (a
# worktree's scratch folder credited to its repo, a confidential row kept as an unnamed cost); a day no CSV holds is pending
mkdir -p "$T/rt/delta/docs" "$T/usage/hostx/calls"
cat > "$T/rt.py" <<'PY'
import sys, os, re, json, subprocess, datetime as dt, zoneinfo
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
h.board_tz = lambda: "America/Los_Angeles"   # the windows' zone, whatever the host's
root, usage = Path(sys.argv[2]), Path(sys.argv[3])
tz = zoneinfo.ZoneInfo("America/Los_Angeles")
at = dt.datetime(2026, 11, 2, 14, 0, tzinfo=tz).timestamp()
t10 = dt.datetime(2026, 11, 2, 10, 0, tzinfo=tz)
k = h._keel()
repo = root / "delta"
def git(*a, when=None):
    env = dict(os.environ)
    if when:
        env.update(GIT_AUTHOR_DATE=when.isoformat(), GIT_COMMITTER_DATE=when.isoformat())
    subprocess.run(["git", "-C", str(repo)] + list(a), check=True, capture_output=True, env=env)
doc = repo / "docs" / "tide-2026-11-01.md"
item = "- **%s — %s**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:%s\n\n"
head = "# Tide tables — fixture\n\nStatus: building — 0 of 2 decisions answered · action plan: 1 of 2 steps done · handed over 2026-11-01\n\n## Decisions\n\n"
plan = ("## Action plan\n\n- **S1 — the log** — writes it · session `worker` | project `delta` | — · status: done 2026-11-02 claude/x/a\n"
        "- **S2 — the reader** — reads it · session `worker` | project `delta` | — · after: S1 · status: not started\n")
subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
doc.write_text(head + item % ("D1", "Which road", "") + item % ("D2", "Which lane", "") + plan)
git("add", "-A"); git("commit", "-q", "-m", "doc", when=t10 - dt.timedelta(days=1))
doc.write_text(head + item % ("D1", "Which road", "\n  B") + item % ("D2", "Which lane", "") + plan)   # D10: typed below the marker
git("commit", "-qam", "owner answers D1", when=t10)
yolo = k.YOLO_ANSWER % ("2026-11-02", "A")
doc.write_text(head + item % ("D1", "Which road", "\n  B") + item % ("D2", "Which lane", " " + yolo) + plan)
git("commit", "-qam", "yolo takes D2", when=t10 + dt.timedelta(hours=1))
(repo / "docs" / "qz-sealed-2026-11-01.md").write_text(head + item % ("D1", "Hidden", ""))
git("add", "-A"); git("commit", "-qm", "a fenced doc", when=t10 - dt.timedelta(days=1))
(repo / "docs" / "qz-sealed-2026-11-01.md").write_text(head + item % ("D1", "Hidden", " A"))
git("commit", "-qam", "a fenced doc's answer", when=t10)
(repo / "docs" / "filed-2026-11-01.md").write_text(head.replace("Tide tables", "Filed") + item % ("D1", "Born answered", " A"))
git("add", "-A"); git("commit", "-qm", "a doc born answered: decided elsewhere", when=t10)
(repo / "docs" / "record").mkdir()
git("mv", "docs/filed-2026-11-01.md", "docs/record/filed-2026-11-01.md")
git("commit", "-qm", "a doc filed: its answers are not new", when=t10 + dt.timedelta(hours=2))
twin = root / "delta-twin"   # a second checkout of the name (a private repo and its public twin)
subprocess.run(["git", "init", "-q", "-b", "main", str(twin)], check=True)
(twin / "docs").mkdir()
def tgit(*a, when=None):
    env = dict(os.environ, GIT_AUTHOR_DATE=when.isoformat(), GIT_COMMITTER_DATE=when.isoformat())
    subprocess.run(["git", "-C", str(twin)] + list(a), check=True, capture_output=True, env=env)
(twin / "docs" / "twin-2026-11-01.md").write_text(head.replace("Tide tables", "Twin") + item % ("D7", "On the twin", ""))
tgit("add", "-A", when=t10); tgit("commit", "-qm", "doc", when=t10 - dt.timedelta(days=1))
(twin / "docs" / "twin-2026-11-01.md").write_text(head.replace("Tide tables", "Twin") + item % ("D7", "On the twin", "\n  B"))
tgit("commit", "-qam", "answer", when=t10)
csv_head = ",".join(["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls",
                     "input", "output", "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k",
                     "cost", "first", "last", "account", "branch"])
def row(project, cost, branch=""):
    z = t10.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return ",".join(["2026-11-02", "hostx", "claude-code", "s1", "t", project, "m", "high", "", "main", "", "1",
                     "0", "0", "0", "0", "0", "0", "0", str(cost), z, z, "", branch])
scratch = "/private/tmp/claude-501/%s--claude-worktrees-w/%s/scratchpad/x" % (re.sub(r"[^A-Za-z0-9]", "-", str(repo)), "0" * 8 + "-0000-0000-0000-" + "0" * 12)
(usage / "hostx" / "calls" / "2026-11-02.csv").write_text("\n".join([csv_head, row(str(repo), 3.0), row(scratch, 2.0), row("(confidential)", 5.0)]) + "\n")
(usage / "hostx" / ".collected-hour").write_text("{}\n")   # a node: it collects its last day hourly, so its day is whole
(usage / "here" / "calls").mkdir(parents=True)   # this Mac's own CSV for the day, written at its first tick: partial
(usage / "here" / "calls" / "2026-11-02.csv").write_text("\n".join([csv_head, row(str(repo), 7.0).replace(",hostx,", ",here,")]) + "\n")
os.environ["USAGE_HOST"] = "here"
class Fence:
    torn = blind = False
    def source_hidden(self, p): return "qz-sealed" in str(p)
    def scrub(self, v): return v.replace("tide", "<s>")
helmlib.repo_tops = lambda: {"delta": [repo, twin]}
helmlib.guarded = lambda r, **kw: False
helmlib.guard_unread = lambda *a, **kw: False
h._doc_fence = lambda: Fence()
helmlib.list_plans = lambda: []
since = dt.datetime(2026, 10, 27, 7, 0, tzinfo=tz).timestamp()
print([(w, r, rel, i, p) for _, w, r, rel, i, _, p, _ in h.git_answers(since, Fence())])
# a curated landing: answered on its branch at 10:00, landed at 13:00 as one commit adding the doc, the branch gone
git("checkout", "-qb", "feat")
land = repo / "docs" / "land-2026-11-01.md"
land.write_text(head.replace("Tide tables", "Land") + item % ("D3", "Landed", ""))
git("add", "-A"); git("commit", "-qm", "doc", when=t10 - dt.timedelta(days=1))
land.write_text(head.replace("Tide tables", "Land") + item % ("D3", "Landed", "\n  A"))
git("commit", "-qam", "answer", when=t10)
git("checkout", "-q", "main")
def land_hours():
    return [dt.datetime.fromtimestamp(t, tz).hour for t, _, _, rel, i, _, _, _ in h.git_answers(since, Fence()) if rel.endswith("land-2026-11-01.md")]
before = land_hours()
land.write_text(head.replace("Tide tables", "Land") + item % ("D3", "Landed", "\n  A"))
git("add", "-A"); git("commit", "-qm", "the curated landing", when=t10 + dt.timedelta(hours=3))
git("branch", "-qD", "feat")
print(before, land_hours())
print(h._rel_in_repo("delta", str(repo) + "/docs/tide-2026-11-01.md", {"delta": [repo]}),
      h._rel_in_repo("delta", "/elsewhere/delta/.claude/worktrees/w/docs/a.md", {"delta": [repo]}), h._rel_in_repo("delta", "docs/b.md", {}))
done, whole = h.doc_steps_done(since, Fence())
print([(s, step, title) for _, s, _, step, title in done], whole)
rows, last = h.usage_spend("2026-10-27", "2026-11-03", Fence(), at)
print(sorted((str(r_), c) for _, r_, _, c in rows), last)
days = h.reports_view({}, at)
d = days[-1]
print(sorted((e["who"], e["d"], e["pick"], e["doc"]) for e in d["events"]), [f["step"] for f in d["finished"]], d["spend"], d.get("spend_pending"))
# a landing joins its doc's step by the branch the stamp names, late log lines of a PR merged long before land nowhere,
# and a landing that stopped and never landed since is on its day (the daily report, 2026-12-28)
pr = lambda n, when, br, title: {"number": n, "state": "MERGED", "mergedAt": when.isoformat(), "headRefName": br, "title": title, "url": "https://example.invalid/%d" % n}
marks = repo / ".git" / "claude"; marks.mkdir(exist_ok=True)
(marks / "autofinished").write_text("".join("%s %s\n" % (t10.isoformat(), x) for x in (
    "launched claude/x/long-ago #7", "launched claude/x/c #30", "stopped claude/x/2026-11-02-gauge G11 ⚠ step 11 — CI is red on tide.", "stopped claude/x/c G1 ⚠ step 1 — review: once.")))
os.environ["PLAN_PROJECTS_ROOT"] = str(root)
got = h.reports_view({str(repo): [pr(12, t10, "claude/x/a", "helm: the log"), pr(13, t10, "claude/x/z", "A door"), pr(14, t10, "claude/x/y", "Docs: a line"),
                                  pr(7, t10 - dt.timedelta(days=40), "claude/x/long-ago", "Old"), pr(30, t10 + dt.timedelta(hours=1), "claude/x/c", "helm: fixes it")]}, at)[-1]
del os.environ["PLAN_PROJECTS_ROOT"]
print([(g["id"], g["done"], g["of"], [(s["step"], [p["what"] for p in s["prs"]]) for s in g["steps"]]) for g in got["groups"]], [x["what"] for x in got["landed"]],
      [[x["what"] for x in got[part]] for part in ("fixes", "upkeep", "orphans")], [(x["what"], x["why"]) for x in got["stopped"]], got["brief"]["state"])
print(h.reports_view({}, at, covered=[str(doc)])[-1]["finished"])   # a doc a plan.json ship names: its ship counts it
at3 = dt.datetime(2026, 11, 3, 14, 0, tzinfo=tz).timestamp()
os.environ["PLAN_PROJECTS_ROOT"] = str(root)
real_merged, real_sort = h.day_ships.merged_since, h.day_ships.sort_day
seen = []
for read in (-3600, 3600):   # the log's #7 at t10: newer than GitHub's last answer it stands, older it is GitHub's to tell
    h.day_ships.merged_since = lambda *_a: ([], t10.timestamp() + read)
    seen.append("#7" in [x["what"] for x in h.reports_view({}, at)[-1]["landed"]])
h.day_ships.merged_since, h.day_ships.sort_day = real_merged, lambda *_a: 1 / 0
said, sys.stderr = sys.stderr, open(os.devnull, "w")   # it says so there
loose = h.reports_view({}, at)[-1]
sys.stderr = said
assert seen == [True, False] and loose["groups"] is None and loose["landed"], (seen, loose)   # a sort that fails leaves the plain list
h.day_ships.sort_day = real_sort
del os.environ["PLAN_PROJECTS_ROOT"]
starts = []
real_live, h._usage_live = h._usage_live, lambda _ur, start, _at: starts.append(start)
h.usage_spend("2026-09-01", "2026-11-03", Fence(), at, "2026-11-03")   # a finished ship's older weeks are never priced live
assert starts == ["2026-11-03"], starts
h._usage_live = real_live
d2 = h.reports_view({}, at3)[-1]   # a day past the CSVs: priced live from this Mac's transcripts (the suite's HOME has none)
h._usage_live = lambda *a, **kw: None
d3 = h.reports_view({}, at3)[-1]   # the live read unavailable: counted tonight, never $0
d4 = h.reports_view({}, at)[-1]    # no live read on a day this Mac's CSV holds: its first tick's file is partial, so pending
print(d2["date"], d2.get("spend_pending"), d2["spend"], "|", d3.get("spend_pending"), d3["spend"], "|", d4.get("spend_pending"))
# a decision made before the window that a landing re-adds counts nothing (its branch still holds the answer commit); a
# brief under docs/handoff/ copying an answered item counts nothing, its own Redesign? item does
git("checkout", "-qb", "old")
old = repo / "docs" / "old-2026-10-01.md"
old.write_text(head.replace("Tide tables", "Old") + item % ("D4", "Long ago", ""))
git("add", "-A"); git("commit", "-qm", "doc", when=t10 - dt.timedelta(days=11))
old.write_text(head.replace("Tide tables", "Old") + item % ("D4", "Long ago", "\n  B"))
git("commit", "-qam", "answer", when=t10 - dt.timedelta(days=10))
git("checkout", "-q", "main")
old.write_text(head.replace("Tide tables", "Old") + item % ("D4", "Long ago", "\n  B"))
git("add", "-A"); git("commit", "-qm", "the landing", when=t10 + dt.timedelta(hours=4))
(repo / "docs" / "handoff").mkdir()
(repo / "docs" / "handoff" / "2026-11-02-tide.md").write_text(head + item % ("D1", "Which road", " B") + item % ("D5", "Redesign? the road", " A"))
git("add", "-A"); git("commit", "-qm", "a brief", when=t10 + dt.timedelta(hours=5))
print([(rel, i, p) for _, _, _, rel, i, _, p, _ in h.git_answers(since, Fence()) if "old-" in rel or "handoff" in rel])
relay = "Relayed from skipper (a skipper, 2026-11-20): B — session abc123"
opts = k.parse(head + item % ("D9", "Q", ""))[1][0]["options"]
print(h._answer_pick(k, relay, opts, "old"), h._answer_pick(k, relay, opts, "new"))   # keel's own read of each shape
print(h._checkout_of(str(repo) + "/modules/x", {"delta": [repo], "x": [root / "x"]}), h._checkout_of("/nowhere/x", {"delta": [repo]}))
sid = "0" * 8 + "-0000-0000-0000-" + "0" * 12   # another host's scratch folder: its repo by the folder's tail, never a longer name
print(h._scratch_repo("/private/tmp/claude-501/-home-u-projects-delta--claude-worktrees-x/%s/scratchpad/y" % sid),
      h._scratch_repo("/private/tmp/claude-501/-home-u-projects-delta/%s/scratchpad" % sid), h._scratch_repo("/private/tmp/claude-501/-home-u-projects-deltax/%s/scratchpad" % sid),
      end=" ")
helmlib.repo_tops = lambda: {"delta": [repo, twin], "twin": [root / "nowhere-twin"]}   # a worktree topic naming another repo
print(h._scratch_repo("/private/tmp/claude-501/-home-u-projects-delta--claude-worktrees-move-projects-twin/%s/scratchpad" % sid))
helmlib.repo_tops = lambda: {"delta": [repo, twin]}
# another Mac collecting once a day (no .collected-hour): its newest CSV day is partial and the day before it lacks that
# file's 00:00-07:00 tail, so the whole days stop two before it; one that stopped collecting caps nothing, nor does a host
# that collects hourly; a Finder duplicate is no day
(usage / "macb" / "calls").mkdir(parents=True)
(usage / "macb" / "calls" / "2026-11-03.csv").write_text(csv_head + "\n")
(usage / "macb" / "calls" / "2026-11-03 2.csv").write_text(csv_head + "\n")
h._usage_live = lambda ur, start, at=None: ([], dt.datetime.fromtimestamp(at, tz).date().isoformat())
capped = [h.usage_spend("2026-10-27", "2026-11-09", Fence(), a_)[1] for a_ in (at3, at3 + 5 * 86400)]
(usage / "macb" / ".collected-hour").write_text("{}\n")
print(capped, h.usage_spend("2026-10-27", "2026-11-09", Fence(), at3)[1])
PY
check "$(python3 "$T/rt.py" "$B" "$T/rt" "$T/usage" 2>&1)" "[('you', 'delta', 'docs/filed-2026-11-01.md', 'D1', 'A'), ('you', 'delta', 'docs/tide-2026-11-01.md', 'D1', 'B'), ('you', 'delta', 'docs/twin-2026-11-01.md', 'D7', 'B'), ('yolo', 'delta', 'docs/tide-2026-11-01.md', 'D2', 'A')]
[10] [10]
docs/tide-2026-11-01.md docs/a.md docs/b.md
[('doc:delta:docs/<s>-2026-11-01.md', 'S1', 'the log')] {}
[('None', 5.0), ('delta', 2.0), ('delta', 3.0), ('delta', 7.0)] 2026-11-02
[('yolo', '2', 'A', 'docs/<s>-2026-11-01.md'), ('you', '1', 'A', 'docs/filed-2026-11-01.md'), ('you', '1', 'B', 'docs/<s>-2026-11-01.md'), ('you', '3', 'A', 'docs/land-2026-11-01.md'), ('you', '7', 'B', 'docs/twin-2026-11-01.md')] ['S1'] {'repo:delta': 12.0, 'confidential': 5.0} None
[('doc:delta:docs/<s>-2026-11-01.md', 1, 2, [('S1', ['#12'])])] ['#30', '#12', '#13', '#14'] [['#30'], ['#14'], ['#13']] [('gauge', 'CI is red on <s>.')] ok
[]
2026-11-03 None {} | True {} | True
[('docs/handoff/2026-11-02-tide.md', 'D5', 'A')]
words B
delta None
delta delta None delta
['2026-11-01', '2026-11-08'] 2026-11-03" \
  "report-truth: git answers by keel's shapes (the owner's letter typed below the marker, a yolo take, a doc added answered once and its filed copy not again, every checkout of a name; never a fenced doc's), an answer kept at its branch time after a curated landing, an absolute ref cut to its repo, a path through the scope scrub, steps a Course doc stamps done (never a plan ship's doc), usage spend (a scratch folder credited to its repo, a confidential row's cost unnamed, this Mac's partial day priced live, its CSV kept where the live read holds less), a day past the CSVs priced live, else pending; a pre-window answer a landing re-adds and a brief's copied item never count (its Redesign? item does), keel's pick by the item's shape, a subfolder's spend credited to its checkout"

# keel-answer-shapes S10: doc_decisions exports pick_mode and rec (including "none"), ASK_FIELDS / SKIPPER_ASK_COPY /
# BOARD_SIG_KEYS carry pick_mode while CARD_HASH_KEYS leaves it out, and Reports' _answer_pick reads marked sets
mkdir -p "$T/s10/delta/docs"
cat > "$T/s10.py" <<'PY'
import sys, os, subprocess, datetime as dt, zoneinfo
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
k = h._keel()
root = Path(sys.argv[2])
os.environ["PLAN_CACHE_DIR"] = str(root / "cache")
doc_text = """# Alerts — S10 fixture

## Decisions

- **D1 — Which channels?**
  - A — mail
  - B — chat
  - C — digest

  Pick: any
  Reversible: yes

  ➤ Recommended: A + C

  ➤ Answer:

- **D2 — Quiet night?**
  - A — mail
  - B — chat

  Pick: any
  Reversible: yes

  ➤ Recommended: none

  ➤ Answer:

- **D3 — Unclear pick-any**
  - A — mail
  - B — chat

  Pick: any
  Reversible: yes

  ➤ Recommended: whichever fits

  ➤ Answer:

- **D4 — Plain pick**
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: B

  ➤ Answer:
"""
_, decs = helmlib.doc_decisions(k, doc_text)
assert decs["D1"].get("pick_mode") == "any" and decs["D1"]["rec"] == "A + C" and decs["D1"]["tier"] == ["safe", ""], decs["D1"]
assert decs["D2"].get("pick_mode") == "any" and decs["D2"]["rec"] == "none" and decs["D2"]["tier"] == ["safe", ""], decs["D2"]
assert decs["D3"].get("pick_mode") == "any" and decs["D3"]["rec"] == "" and decs["D3"]["tier"] == ["yours", "no set"], decs["D3"]
assert "pick_mode" not in decs["D4"] and decs["D4"]["rec"] == "B", decs["D4"]
assert "pick_mode" in h.ASK_FIELDS and "pick_mode" in h.SKIPPER_ASK_COPY and "pick_mode" in h.BOARD_SIG_KEYS
assert "pick_mode" not in h.CARD_HASH_KEYS
card_a = {"column": "Owner", "kind": "ask", "repo": "delta", "ref": "docs/a.md#D1", "title": "Q"}
card_b = dict(card_a, pick_mode="any")
assert h.card_hash(card_a) == h.card_hash(card_b)
assert h.board_sig({"columns": [{"name": "Owner", "cards": [card_a]}]}) != h.board_sig({"columns": [{"name": "Owner", "cards": [card_b]}]})
opts = [["A", "mail"], ["B", "chat"], ["C", "digest"]]
relay_set = "Relayed from skipper (a skipper, 2026-12-08): A + C — session abc123"
assert h._answer_pick(k, "A + C", opts, "new", "any") == "A + C"
assert h._answer_pick(k, "none", opts, "new", "any") == "none"
assert h._answer_pick(k, relay_set, opts, "new", "any") == "A + C"
assert h._answer_pick(k, relay_set, opts, "old", "any") == "words"
assert h._answer_pick(k, "= recommended", opts, "new", "any") == "recommended"
assert h._answer_pick(k, "not listed", opts, "new", "any") == "words"
assert h._answer_pick(k, "A + C", opts, "new", None) == "words"
# keel-letter-condition: the owner's `B - <words>` reads B under intake's judged line (its grant), words without one
cond = "B - with a weekly summary"
cond_grant = k._conditions().candidate(k, cond, opts)[2]
assert h._answer_pick(k, cond, opts, "new") == "words" and h._answer_pick(k, cond, opts, "new", None, {cond_grant}) == "B"
repo = root / "delta"
tz = zoneinfo.ZoneInfo("America/Los_Angeles")
t10 = dt.datetime(2026, 12, 8, 10, 0, tzinfo=tz)
def git(*a, when):
    env = dict(os.environ, GIT_AUTHOR_DATE=when.isoformat(), GIT_COMMITTER_DATE=when.isoformat())
    subprocess.run(["git", "-C", str(repo)] + list(a), check=True, capture_output=True, env=env)
subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
f = repo / "docs" / "sets-2026-12-08.md"
f.write_text(doc_text)
git("add", "-A", when=t10 - dt.timedelta(days=1))
git("commit", "-qm", "doc", when=t10 - dt.timedelta(days=1))
f.write_text(doc_text.replace("➤ Recommended: A + C\n\n  ➤ Answer:", "➤ Recommended: A + C\n\n  ➤ Answer:\n  A + C")
             .replace("➤ Recommended: none\n\n  ➤ Answer:", "➤ Recommended: none\n\n  ➤ Answer:\n  none"))
git("commit", "-qam", "answer sets", when=t10)
f.write_text(f.read_text().replace("➤ Answer:\n  A + C", "➤ Answer:\n  A + C\n\n  > note"))
git("commit", "-qam", "note only", when=t10 + dt.timedelta(minutes=5))
f.write_text(f.read_text().replace("➤ Answer:\n  A + C", "➤ Answer:\n  B + C"))
git("commit", "-qam", "change set", when=t10 + dt.timedelta(minutes=10))
class Fence:
    torn = blind = False
    def source_hidden(self, p): return False
    def scrub(self, v): return v
helmlib.repo_tops = lambda: {"delta": [repo]}
helmlib.guarded = lambda r, **kw: False
helmlib.guard_unread = lambda *a, **kw: False
since = dt.datetime(2026, 12, 7, 7, 0, tzinfo=tz).timestamp()
got = [(i, p) for _, _, _, _, i, _, p, _ in h.git_answers(since, Fence())]
assert got == [("D1", "A + C"), ("D2", "none"), ("D1", "B + C")], got

# reports_view: board/attention set picks read canonically (not words/pick), letter->set change is kept, and cross-week dedup matches sets
import json
d0 = dt.datetime(2026, 12, 4, 10, 0, tzinfo=tz)
d1 = dt.datetime(2026, 12, 5, 10, 0, tzinfo=tz)
d3 = dt.datetime(2026, 12, 7, 10, 0, tzinfo=tz)
at_rv = dt.datetime(2026, 12, 8, 14, 0, tzinfo=tz).timestamp()
h.board_tz = lambda: "America/Los_Angeles"
h._doc_fence = lambda: Fence()
helmlib.list_plans = lambda: []
act_file = root / "actions.jsonl"
act_rows = [
    {"id": "e1", "kind": "answer", "key": "delta@claude/x:docs/s.md#D1", "text": "A + C", "at": d0.timestamp()},
    {"id": "e2", "kind": "answer", "key": "delta@claude/x:docs/s.md#D2", "text": "A", "at": d0.timestamp()},
    {"id": "e4", "kind": "answer", "key": "delta@claude/x:docs/s.md#D4", "text": "none", "at": d0.timestamp()},
]
act_file.write_text("\n".join(json.dumps(r) for r in act_rows) + "\n")
h.state_actions_file = lambda: act_file
h.cache_actions_file = lambda: root / "no-actions.jsonl"
h.read_board_state = lambda: {"drained": {"e1", "e2", "e4"}, "receipts": {}}
att_dir = root / "attention"
att_dir.mkdir()
(att_dir / "2026-12-04.jsonl").write_text(json.dumps({
    "ts": d0.isoformat(), "cwd": str(repo), "event": "Relay", "type": "skipper",
    "detail": "docs/s.md#D3 — A + C — session s1",
}) + "\n")
os.environ["ATTENTION_LOG_DIR"] = str(att_dir)
h.git_answers = lambda since_, fence_: [
    (d0.timestamp(), "you", "delta", "docs/s.md", "D1", "Q1", "A + C", "A + C"),
    (d1.timestamp(), "you", "delta", "docs/s.md", "D2", "Q2", "A + C", "A + C"),
    (d3.timestamp(), "you", "delta", "docs/s.md", "D1", "Q1", "A + C", "A + C"),
    (d3.timestamp(), "you", "delta", "docs/s.md", "D4", "Q4", "none", "none"),
]
h.doc_steps_done = lambda *a, **kw: ([], {})
h.usage_spend = lambda *a, **kw: ([], None)
h._usage_live = lambda *a, **kw: None
by_day = {day["date"]: [(e["d"], e["who"], e["pick"]) for e in day["events"]] for day in h.reports_view({}, at_rv)}
assert sorted(by_day["2026-12-04"]) == [("1", "you", "A + C"), ("2", "you", "A"), ("3", "auto", "A + C"), ("4", "you", "none")], by_day["2026-12-04"]
assert by_day["2026-12-05"] == [("2", "you", "A + C")], by_day["2026-12-05"]
assert by_day["2026-12-07"] == [], by_day["2026-12-07"]
print("PASS")
PY
check "$(python3 "$T/s10.py" "$B" "$T/s10" 2>&1)" "PASS" \
  "S10: doc_decisions exports pick_mode and rec (including none), ASK_FIELDS/SKIPPER_ASK_COPY/BOARD_SIG_KEYS carry pick_mode while CARD_HASH_KEYS omits it, and Reports' _answer_pick/git_answers read marked sets"

# report-truth's third landing review (2026-11-29): a remembered answer is judged by the checkout it was read from, so a
# checkout guarded since shows nothing though a sibling of its name stays open; an older row with no checkout is kept
# only where its name has one checkout; rows remembered under another SEEN_KEY are forgotten
mkdir -p "$T/rtg"
cat > "$T/rtg.py" <<'PY'
import sys, os, json, subprocess, datetime as dt, zoneinfo
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
root = Path(sys.argv[2])
os.environ["PLAN_CACHE_DIR"] = str(root / "cache")
tz = zoneinfo.ZoneInfo("America/Los_Angeles")
t10 = dt.datetime(2026, 11, 2, 10, 0, tzinfo=tz)
since = dt.datetime(2026, 10, 27, 7, 0, tzinfo=tz).timestamp()
item = "- **D1 — Private question**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:%s\n\n"
head = "# Gamma — fixture\n\nStatus: building — 0 of 1 decisions answered · handed over 2026-11-01\n\n## Decisions\n\n"
held, other = root / "held" / "gamma", root / "open" / "gamma"
for r in (held, other):
    subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
    (r / "docs").mkdir()
def git(r, *a, when):
    env = dict(os.environ, GIT_AUTHOR_DATE=when.isoformat(), GIT_COMMITTER_DATE=when.isoformat())
    subprocess.run(["git", "-C", str(r)] + list(a), check=True, capture_output=True, env=env)
doc = held / "docs" / "g-2026-11-01.md"
doc.write_text(head + item % "")
git(held, "add", "-A", when=t10); git(held, "commit", "-qm", "doc", when=t10 - dt.timedelta(days=1))
doc.write_text(head + item % " B")
git(held, "commit", "-qam", "answer", when=t10)
(other / "docs" / "x.md").write_text("x\n")
git(other, "add", "-A", when=t10); git(other, "commit", "-qm", "x", when=t10)
class Fence:
    torn = blind = False
    def source_hidden(self, p): return False
    def scrub(self, v): return v
helmlib.repo_tops = lambda: {"gamma": [held, other]}
guard = []
helmlib.guarded = lambda r, **kw: any(g in str(r) for g in guard)
ans = lambda: [(i, p) for _, _, _, _, i, _, p, _ in h.git_answers(since, Fence())]
first = ans()
cache = json.loads(h._answers_cache().read_text())
guard.append("/held/")
git(held, "commit", "--allow-empty", "-qm", "later", when=t10)   # nothing new to read: only the replay could show it
after = ans()
row = [t10.timestamp(), "you", "gamma", "docs/g-2026-11-01.md", "D1", "Private question", "B", "B"]   # an 8-field row
guard.clear()
h._window_answers = lambda *a, **kw: True   # the history reads nothing: the replay alone
h._redate = lambda *a, **kw: None
h._answers_cache().write_text(json.dumps({"_seen": [row], "_seen_v": h.SEEN_KEY}))
two = ans()
helmlib.repo_tops = lambda: {"gamma": [held]}
h._answers_cache().write_text(json.dumps({"_seen": [row], "_seen_v": h.SEEN_KEY}))
one = ans()
h._answers_cache().write_text(json.dumps({"_seen": [row], "_seen_v": "s0:"}))
print(first, after, two, one, ans(), len(cache["_seen"][0]), cache.get("_seen_v") == h.SEEN_KEY)
PY
check "$(python3 "$T/rtg.py" "$B" "$T/rtg" 2>&1)" "[('D1', 'B')] [] [] [('D1', 'B')] [] 9 True" \
  "report-truth's third landing review: a remembered answer follows its own checkout (guarded since: hidden, a sibling open or not), an older row without one is kept only where its name has one checkout, another SEEN_KEY's rows are forgotten"

# report-truth's landing review (2026-11-26): an edit that keeps an answer's pick is no new decision; an item answered twice
# in a window shows the answer that stands; another source's answer hides git's copy in its own window only; a session's
# CSV and live rows are compared per session-day (its calls move branch); no CSV of this Mac's and no live read is
# pending; a pending day lists no partial rows; a reader that raises drops only its own figures
mkdir -p "$T/rt2"
cat > "$T/rt2.py" <<'PY'
import sys, os, json, subprocess, datetime as dt, zoneinfo
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
T = Path(sys.argv[2])
tz = zoneinfo.ZoneInfo("America/Los_Angeles")
h.board_tz = lambda: "America/Los_Angeles"
wed = dt.datetime(2026, 11, 4, 10, 0, tzinfo=tz); mon = wed - dt.timedelta(days=2)
at = (wed + dt.timedelta(hours=4)).timestamp()
class Fence:
    torn = blind = False
    def source_hidden(self, p): return False
    def scrub(self, v): return v
head = "# Gamma — fixture\n\nStatus: building — 0 of 1 decisions answered\n\n## Decisions\n\n"
item = "- **%s — %s**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:%s\n\n"
repo = T / "projects" / "gamma"
subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True); (repo / "docs").mkdir()
def git(*a, when):
    env = dict(os.environ, GIT_AUTHOR_DATE=when.isoformat(), GIT_COMMITTER_DATE=when.isoformat())
    subprocess.run(["git", "-C", str(repo)] + list(a), check=True, capture_output=True, env=env)
def doc(*answers):
    return head + "".join(item % (i, "Q " + i, a) for i, a in answers)
g = repo / "docs" / "g-2026-11-01.md"
g.write_text(doc(("D1", ""), ("D2", ""))); git("add", "-A", when=mon); git("commit", "-qm", "doc", when=mon - dt.timedelta(days=1))
g.write_text(doc(("D1", " A"), ("D2", ""))); git("commit", "-qam", "D1 A (the relay, Monday)", when=mon)
g.write_text(doc(("D1", " A"), ("D2", " I think about it"))); git("commit", "-qam", "D2 words", when=wed - dt.timedelta(hours=3))
g.write_text(doc(("D1", " A"), ("D2", " I think about it, more"))); git("commit", "-qam", "D2 words edited: the same pick", when=wed - dt.timedelta(hours=2))
g.write_text(doc(("D1", " A"), ("D2", " B"))); git("commit", "-qam", "D2 B", when=wed - dt.timedelta(hours=1))
g.write_text(doc(("D1", " B"), ("D2", " B"))); git("commit", "-qam", "D1 B", when=wed)
att = T / "att"; att.mkdir()
(att / "2026-11-02.jsonl").write_text(json.dumps({"ts": mon.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "event": "Relay",
                                                   "type": "escalated", "cwd": str(repo), "detail": "docs/g-2026-11-01.md#D1 — A"}) + "\n")
os.environ["ATTENTION_LOG_DIR"] = str(att)
helmlib.repo_tops = lambda: {"gamma": [repo]}
helmlib.guarded = lambda r, **kw: False
helmlib.list_plans = lambda: []
h._doc_fence = lambda: Fence()
h._repo_of_cwd = lambda c: "gamma"
real_spend = h.usage_spend
h.usage_spend = lambda *a, **kw: None
h.doc_steps_done = lambda *a, **kw: ([], {})
print([(dt.datetime.fromtimestamp(t, tz).strftime("%a %H:%M"), i, p) for t, _, _, _, i, _, p, _ in h.git_answers(at - 7 * 86400, Fence())])
print([(d["date"], sorted((e["d"], e["pick"]) for e in d["events"])) for d in h.reports_view({}, at) if d["events"]])
def boom(*a, **kw): raise ValueError("a bad cell")
h.doc_steps_done = boom
print(sum(len(d["events"]) for d in h.reports_view({}, at)))
usage = T / "usage2"; (usage / "hostx" / "calls").mkdir(parents=True); (usage / "here" / "calls").mkdir(parents=True)
os.environ.update(USAGE_DATA=str(usage), USAGE_HOST="here")
z = wed.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
cols = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls", "input",
        "output", "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account", "branch"]
def row(host, cost, branch=""):
    v = dict.fromkeys(cols, "0"); v.update(day="2026-11-04", host=host, session="s1", project=str(repo), cost=str(cost), first=z, last=z, branch=branch)
    return ",".join(v[c] for c in cols)
(usage / "hostx" / "calls" / "2026-11-04.csv").write_text(",".join(cols) + "\n" + row("hostx", 3.0) + "\n")
h._usage_live = lambda *a, **kw: None
print(real_spend("2026-10-29", "2026-11-04", Fence(), at)[1] == "")   # nothing of this Mac's, no live read: pending
(usage / "here" / "calls" / "2026-11-04.csv").write_text(",".join(cols) + "\n" + row("here", 2.0) + "\n")
h._usage_live = lambda *a, **kw: ([{"day": "2026-11-04", "session": "s1", "project": str(repo), "branch": "claude/x/a", "first": z, "last": z, "cost": 5.0}], "2026-11-04")
print(sorted((b, c) for _, _, b, c in real_spend("2026-10-29", "2026-11-04", Fence(), at)[0]))   # the session's $2 is inside its $5
h._usage_live = lambda *a, **kw: None
h.usage_spend = real_spend
d = h.reports_view({}, at)[-1]
print(d.get("spend_pending"), d["spend"])   # this Mac's newest CSV day, no live read: pending, and no partial rows
# a relay's A on Tuesday stands for git's copy of A beside it, never for the owner's B typed into the doc on Wednesday
with open(att / "2026-11-02.jsonl", "a") as f:
    f.write(json.dumps({"ts": (mon + dt.timedelta(days=1)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "event": "Relay",
                        "type": "escalated", "cwd": str(repo), "detail": "docs/g-2026-11-01.md#D2 — A"}) + "\n")
print([(d["date"], sorted((e["d"], e["pick"]) for e in d["events"])) for d in h.reports_view({}, at) if d["events"]])
PY
check "$(python3 "$T/rt2.py" "$B" "$T/rt2" 2>&1)" "[('Mon 10:00', 'D1', 'A'), ('Wed 07:00', 'D2', 'words'), ('Wed 09:00', 'D2', 'B'), ('Wed 10:00', 'D1', 'B')]
[('2026-11-02', [('1', 'A')]), ('2026-11-04', [('1', 'B'), ('2', 'B')])]
3
True
[('', 3.0), ('claude/x/a', 5.0)]
True {}
[('2026-11-02', [('1', 'A')]), ('2026-11-03', [('2', 'A')]), ('2026-11-04', [('1', 'B'), ('2', 'B')])]" \
  "report-truth review: a note keeping the pick is no decision, a twice-answered item shows its standing answer, a relay hides git's copy in its own window only and never a changed letter, a reader that raises drops only its figures, no CSV of this Mac's is pending, a session-day's live rows stand for its CSV rows, a pending day lists no partial rows"

# report-truth's fix round (2026-11-27): a read git would not answer is never cached under the commit's sha as "no
# answers"; an answer is dated by the commits that brought it in, after the newest that took it out: one cleared and given
# again counts at its new time, a rebased branch carrying main's answer under an old author time dates nothing, and a main
# commit holding the item open between a branch's answer and its landing leaves the landing a copy; a stash is no ref
mkdir -p "$T/rt3"
cat > "$T/rt3.py" <<'PY'
import sys, os, json, subprocess, datetime as dt, zoneinfo
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
T = Path(sys.argv[2])
tz = zoneinfo.ZoneInfo("America/Los_Angeles")
wed = dt.datetime(2026, 11, 4, 10, 0, tzinfo=tz)
since = (wed - dt.timedelta(days=3)).timestamp()
day = lambda n: wed - dt.timedelta(days=n)
class Fence:
    torn = blind = False
    def source_hidden(self, p): return False
    def scrub(self, v): return v
head = "# Epsilon — fixture\n\nStatus: building — 0 of 1 decisions answered\n\n## Decisions\n\n"
item = "- **D1 — Which**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:%s\n\n"
def mk(name):
    repo = T / name
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True); (repo / "docs").mkdir()
    return repo, repo / "docs" / "e-2026-10-20.md"
def git(repo, *a, when=wed, committed=None):
    env = dict(os.environ, GIT_AUTHOR_DATE=when.isoformat(), GIT_COMMITTER_DATE=(committed or when).isoformat())
    return subprocess.run(["git", "-C", str(repo)] + list(a), check=True, capture_output=True, text=True, env=env).stdout
def answers(repo):
    helmlib.repo_tops = lambda: {repo.name: [repo]}
    return [(dt.datetime.fromtimestamp(t, tz).strftime("%a %H:%M"), i, p) for t, _, _, _, i, _, p, _ in h.git_answers(since, Fence())]
helmlib.guarded = lambda r, **kw: False
repo, e = mk("eps")   # A long ago, cleared, A again in the window
e.write_text(head + item % ""); git(repo, "add", "-A"); git(repo, "commit", "-qm", "doc", when=day(12))
e.write_text(head + item % " A"); git(repo, "commit", "-qam", "A, long ago", when=day(10))
e.write_text(head + item % ""); git(repo, "commit", "-qam", "cleared: reopened", when=day(9))
e.write_text(head + item % " A"); git(repo, "commit", "-qam", "A again")
helmlib.repo_tops = lambda: {"eps": [repo]}
print(repr(h._git_show(repo, "HEAD", "docs/none.md")), h._git_show(repo, "0" * 40, "docs/e-2026-10-20.md"),
      len(h._git_show(repo, "HEAD", "docs/e-2026-10-20.md") or "") > 0)
real = h._git_show
h._git_show = lambda *a: None   # git would not say: a timeout, a lock
print(h.git_answers(since, Fence()), sorted(k_ for k_ in json.loads(h._answers_cache().read_text()) if k_[:2] in (h.ANSWER_KEY[:2], "b7")))
h._git_show = real
print(answers(repo))
repo, e = mk("reb")   # a branch forked before the answer, rebased onto it after: its old author time carries main's answer
tail = "## Notes\n\n%s\n"
e.write_text(head + item % "" + tail % "none"); git(repo, "add", "-A"); git(repo, "commit", "-qm", "doc", when=day(12))
git(repo, "checkout", "-qb", "builder")
e.write_text(head + item % "" + tail % "the builder's"); git(repo, "commit", "-qam", "notes", when=day(9))
git(repo, "checkout", "-q", "main")
e.write_text(head + item % " B" + tail % "none"); git(repo, "commit", "-qam", "owner answers D1 B")
git(repo, "checkout", "-q", "builder"); git(repo, "rebase", "-q", "main", committed=wed + dt.timedelta(hours=2))
git(repo, "checkout", "-q", "main")
print(answers(repo))
repo, e = mk("stamp")   # answered long ago on a branch kept; main holds it open (a step stamp); the landing re-adds it
plan = "## Action plan\n\n- **S1 — x** — y · status: %s\n"
e.write_text(head + item % "" + plan % "not started"); git(repo, "add", "-A"); git(repo, "commit", "-qm", "doc", when=day(12))
git(repo, "checkout", "-qb", "old")
e.write_text(head + item % " B" + plan % "not started"); git(repo, "commit", "-qam", "B on its branch", when=day(10))
git(repo, "checkout", "-q", "main")
e.write_text(head + item % "" + plan % "done 2026-10-29 claude/x/s1"); git(repo, "commit", "-qam", "S1 stamped", when=day(6))
e.write_text(head + item % " B" + plan % "done 2026-10-29 claude/x/s1"); git(repo, "commit", "-qam", "the landing")
print(answers(repo))
repo, e = mk("stash")   # an answer staged, then stashed: on no branch
e.write_text(head + item % ""); git(repo, "add", "-A"); git(repo, "commit", "-qm", "doc", when=day(1))
e.write_text(head + item % " A"); git(repo, "add", "-A"); git(repo, "stash", "push", "-q")
print(answers(repo))
repo, e = mk("prune")   # answered long ago on a branch, landed in the window, the branch then pruned: still a copy
e.write_text(head + item % ""); git(repo, "add", "-A"); git(repo, "commit", "-qm", "doc", when=day(12))
git(repo, "checkout", "-qb", "feat")
e.write_text(head + item % " B"); git(repo, "commit", "-qam", "B on its branch", when=day(10))
git(repo, "checkout", "-q", "main")
e.write_text(head + item % " B"); git(repo, "commit", "-qam", "the landing")
first_pass = answers(repo)
git(repo, "branch", "-qD", "feat")
print(first_pass, answers(repo))
repo, e = mk("stack")   # a stacked branch files the doc away (a delete to a path's own log): no take-out of the answer
e.write_text(head + item % ""); git(repo, "add", "-A"); git(repo, "commit", "-qm", "doc", when=day(12))
git(repo, "checkout", "-qb", "b")
e.write_text(head + item % " A"); git(repo, "commit", "-qam", "A on its branch", when=day(10))
git(repo, "checkout", "-qb", "r"); (repo / "docs" / "record").mkdir()
git(repo, "mv", "docs/e-2026-10-20.md", "docs/record/e-2026-10-20.md"); git(repo, "commit", "-qm", "filed", when=day(8))
git(repo, "checkout", "-q", "main")
e.write_text(head + item % " A"); git(repo, "commit", "-qam", "the landing of b")
print(answers(repo))
repo, e = mk("tie")   # A long ago, then reopened and given again within one second
e.write_text(head + item % ""); git(repo, "add", "-A"); git(repo, "commit", "-qm", "doc", when=day(12))
e.write_text(head + item % " A"); git(repo, "commit", "-qam", "A, long ago", when=day(10))
e.write_text(head + item % ""); git(repo, "commit", "-qam", "reopened")
e.write_text(head + item % " A"); git(repo, "commit", "-qam", "A again, the same second")
print(answers(repo))
PY
check "$(PLAN_CACHE_DIR="$T/rt3/cache" python3 "$T/rt3.py" "$B" "$T/rt3" 2>&1)" "'' None True
[] []
[('Wed 10:00', 'D1', 'A')]
[('Wed 10:00', 'D1', 'B')]
[]
[]
[] []
[]
[('Wed 10:00', 'D1', 'A')]" \
  "report-truth fix round: a path absent at a rev reads empty, a read git will not answer reads None and is never cached, an answer cleared and given again counts at its new time, a rebased branch's old author time dates nothing, a main commit holding the item open leaves a landing a copy, a stash is no ref, a landing stays a copy once its branch is pruned, a doc filed away on a stacked branch takes nothing out, a reopen in the re-give's second still cuts"

# report-truth's second landing review (2026-11-29): a builder's own words on a letter (`— session <id>`) are auto's, while
# the owner's Save a session commits under its agent trailer stays the owner's; a relay logged from a subfolder is the checkout's, so git's copy beside it is no second decision; the
# same letter another source gave earlier in the week is git's copy however late the doc's commit lands
mkdir -p "$T/rt4"
cat > "$T/rt4.py" <<'PY'
import sys, os, json, subprocess, datetime as dt, zoneinfo
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
T = Path(sys.argv[2])
tz = zoneinfo.ZoneInfo("America/Los_Angeles")
h.board_tz = lambda: "America/Los_Angeles"
thu = dt.datetime(2026, 11, 5, 10, 0, tzinfo=tz); mon = thu - dt.timedelta(days=3)
at = (thu + dt.timedelta(hours=4)).timestamp()
class Fence:
    torn = blind = False
    def source_hidden(self, p): return False
    def scrub(self, v): return v
head = "# Delta — fixture\n\nStatus: building — 0 of 4 decisions answered\n\n## Decisions\n\n"
item = "- **%s — %s**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:%s\n\n"
repo = T / "projects" / "delta"
subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True); (repo / "docs").mkdir(); (repo / "modules" / "m").mkdir(parents=True)
def git(*a, when):
    env = dict(os.environ, GIT_AUTHOR_DATE=when.isoformat(), GIT_COMMITTER_DATE=when.isoformat())
    subprocess.run(["git", "-C", str(repo)] + list(a), check=True, capture_output=True, env=env)
def doc(*answers):
    return head + "".join(item % (i, "Q " + i, a) for i, a in answers)
g = repo / "docs" / "e-2026-11-01.md"
g.write_text(doc(("D1", ""), ("D2", ""), ("D3", ""), ("D4", ""))); git("add", "-A", when=mon); git("commit", "-qm", "doc", when=mon - dt.timedelta(days=1))
g.write_text(doc(("D1", " A"), ("D2", ""), ("D3", ""), ("D4", ""))); git("commit", "-qam", "D1 A", when=mon + dt.timedelta(minutes=5))
g.write_text(doc(("D1", " A"), ("D2", ""), ("D3", " B — session s1"), ("D4", ""))); git("commit", "-qam", "D3 B, a builder's relay\n\nCo-Authored-By: Claude Opus", when=thu - dt.timedelta(hours=2))
g.write_text(doc(("D1", " A"), ("D2", ""), ("D3", " B — session s1"), ("D4", " A"))); git("commit", "-qam", "D4 A, the owner's Save applied\n\nCo-Authored-By: Claude Opus", when=thu - dt.timedelta(hours=1))
g.write_text(doc(("D1", " A"), ("D2", " A"), ("D3", " B — session s1"), ("D4", " A"))); git("commit", "-qam", "D2 A, landed Thursday", when=thu)
att = T / "att"; att.mkdir()
def relay(when, cwd, detail):
    return json.dumps({"ts": when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "event": "Relay", "type": "escalated",
                       "cwd": str(cwd), "detail": detail}) + "\n"
(att / "2026-11-02.jsonl").write_text(relay(mon, repo / "modules" / "m", "docs/e-2026-11-01.md#D1 — A")
                                      + relay(mon, repo, "docs/e-2026-11-01.md#D2 — A"))
os.environ["ATTENTION_LOG_DIR"] = str(att)
helmlib.repo_tops = lambda: {"delta": [repo]}
helmlib.guarded = lambda r, **kw: False
helmlib.list_plans = lambda: []
h._doc_fence = lambda: Fence()
h.usage_spend = lambda *a, **kw: None
h.doc_steps_done = lambda *a, **kw: ([], {})
print(sorted((i, w, p) for _, w, _, _, i, _, p, _ in h.git_answers(at - 7 * 86400, Fence())))
print([(d["date"], sorted((e["d"], e["pick"], e["who"]) for e in d["events"])) for d in h.reports_view({}, at) if d["events"]])
PY
check "$(PLAN_CACHE_DIR="$T/rt4/cache" python3 "$T/rt4.py" "$B" "$T/rt4" 2>&1)" "[('D1', 'you', 'A'), ('D2', 'you', 'A'), ('D3', 'auto', 'words'), ('D4', 'you', 'A')]
[('2026-11-02', [('1', 'A', 'you'), ('2', 'A', 'you')]), ('2026-11-05', [('3', 'words', 'auto'), ('4', 'A', 'you')])]" \
  "report-truth second review: a builder's session mark is auto's and the owner's Save under an agent trailer the owner's, a subfolder's relay is the checkout's, a letter another source gave days before is git's copy"

# doc-ships (2026-11-24): a Course doc building on a checkout is a ship on the ladder; a built doc, a doc every step of
# which is done, a guarded repo and a doc a plan.json ship names are not; an untrusted guard list reads nothing
mkdir -p "$T/ds/demo/docs" "$T/ds/demo/docs/record" "$T/ds/secret/docs"
cat > "$T/ds/demo/docs/tide-2026-11-20.md" <<'MD'
# Tide tables — a fixture ship (design, 2026-11-20)

Status: building — 1 of 1 decisions answered · action plan: 1 of 3 steps done · handed over 2026-11-20

## Action plan

- **S1 — the log** — writes it · session `worker` | project `demo` | — · status: done 2026-11-21 claude/x/2026-11-21-a
- **S2 — the reader** — reads it · session `worker` | project `demo` | — · after: S1 · status: wip
- **S3 — gone** — dropped · session `worker` | project `demo` | — · status: superseded
- **S4 — measure** — a week on · session `worker` | project `demo` | — · after: S2 · status: not started
MD
sed -e 's/Status: building/Status: built/' "$T/ds/demo/docs/tide-2026-11-20.md" > "$T/ds/demo/docs/record/built-2026-11-20.md"
sed -e 's/status: wip/status: done 2026-11-22 b/; s/status: not started/status: done 2026-11-23 c/' "$T/ds/demo/docs/tide-2026-11-20.md" > "$T/ds/demo/docs/alldone-2026-11-20.md"
cp "$T/ds/demo/docs/tide-2026-11-20.md" "$T/ds/demo/docs/covered-2026-11-20.md"
cp "$T/ds/demo/docs/tide-2026-11-20.md" "$T/ds/secret/docs/hidden-2026-11-20.md"
mkdir -p "$T/ds/demo/docs/sealed"
cp "$T/ds/demo/docs/tide-2026-11-20.md" "$T/ds/demo/docs/sealed/roadmap-2026-11-20.md"
cp "$T/ds/demo/docs/tide-2026-11-20.md" "$T/ds/demo/docs/wtcovered-2026-11-20.md"
sed -e 's/status: done 2026-11-21 claude\/x\/2026-11-21-a/status: done/' "$T/ds/demo/docs/tide-2026-11-20.md" > "$T/ds/demo/docs/undated-2026-11-20.md"
# a fenced example Status line above the real one is prose, as keel reads it; a scope's word in an open doc is scrubbed
{ printf '# Fenced head\n\n```\nStatus: proposed — an example\n```\n'; sed -n '3,$p' "$T/ds/demo/docs/tide-2026-11-20.md"; } > "$T/ds/demo/docs/fenced-2026-11-20.md"
sed -e 's/# Tide tables/# Moving hush/; s/the log/port hush/' "$T/ds/demo/docs/tide-2026-11-20.md" > "$T/ds/demo/docs/hush-scope-2026-11-20.md"
cat > "$T/ds.py" <<'PY'
import sys, json, datetime
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import helm_render as h, helmlib
root = Path(sys.argv[2])
helmlib.repo_tops = lambda: {"demo": [root / "demo"], "secret": [root / "secret"]}
helmlib.guarded = lambda repo, **kw: "secret" in str(repo)
helmlib.guard_unread = lambda *a, **kw: False
h._github_slug = lambda name: "acme/" + name
h._doc_git = lambda d: (None, None)        # the fixture is no checkout: coverage is judged by the path's spelling
h._checkout_branch = lambda top: "trunk"
class Fence:                               # backlog's Fence's shape: the sealed folder is a confidential scope's
    torn = blind = False
    def source_hidden(self, f):
        return "sealed" in str(f)
    def scrub(self, v):                    # its scope-word scrub: "hush" is a confidential scope's name
        return v.replace("hush", "<scope>")
at = 1796000000                            # 2026-11-29: every stamp below is in the past
covered = [str(root / "demo/docs/covered-2026-11-20.md"), "/elsewhere/demo/.claude/worktrees/t/docs/wtcovered-2026-11-20.md",
           str(root / "demo/docs/undated-2026-11-20.md")]
later = [str(root / "demo/docs/fenced-2026-11-20.md"), str(root / "demo/docs/hush-scope-2026-11-20.md")]
rows = h.doc_ships(covered + later, at=at, fence=Fence())
print(len(rows), [r["id"] for r in rows])
r = rows[0]
print(r["plan"], r["repo"], r["doc"], r["github"], r["mode"], r["skipper"])
print([(b["id"], b["title"], b["status"], b["deps"]) for b in r["bars"]])
print(r["ladder"]["hill"]["steps"], json.dumps(rows) != "")
s1 = r["bars"][0]
print("S1 spans its day:", datetime.datetime.fromtimestamp(s1["started"]).strftime("%Y-%m-%d"), s1["end"] - s1["started"])
u = [x for x in h.doc_ships(covered[:2], at=at, fence=Fence()) if x["doc"].startswith("docs/undated")][0]["bars"][0]
print("undated S1 never ends now:", u["end"] < at, u["end"] == u["started"])
w = [x for x in h.doc_ships(covered[:2], at=at, fence=Fence()) if "fenced" in x["doc"] or "scope" in x["doc"]]
print("scrubbed:", sorted((x["id"], x["plan"], x["github"], [b["title"] for b in x["bars"]][:1]) for x in w))
Fence.torn = True
print(h.doc_ships(at=at, fence=Fence()))
Fence.torn = False
helmlib.guard_unread = lambda *a, **kw: True
print(h.doc_ships(at=at, fence=Fence()))
PY
check "$(python3 "$T/ds.py" "$B" "$T/ds" 2>&1)" "1 ['doc:demo:docs/tide-2026-11-20.md']
Tide tables demo docs/tide-2026-11-20.md https://github.com/acme/demo/blob/trunk/docs/tide-2026-11-20.md None False
[('S1', 'the log', 'done', []), ('S2', 'the reader', 'running', ['S1']), ('S4', 'measure', 'planned', ['S2'])]
[1, 3] True
S1 spans its day: 2026-11-21 86400.0
undated S1 never ends now: True True
scrubbed: [('doc:demo:docs/<scope>-scope-2026-11-20.md', 'Moving <scope>', None, ['port <scope>']), ('doc:demo:docs/fenced-2026-11-20.md', 'Fenced head', 'https://github.com/acme/demo/blob/trunk/docs/fenced-2026-11-20.md', ['the log'])]
[]
[]" \
  "doc-ships: a building Course doc is a ship (its steps as bars, superseded dropped, after: as deps, a GitHub link at the checkout's branch, a done step over its day, an undated one never at now); built, all-done, guarded, fenced and plan-covered docs (a worktree's spelling too) are not; an unread guard list or a torn registry reads none"
# S5: the bytes the page's passkey signs are boardsign's canonical yes, byte for byte: B.landYes, read out of board.js
# and run under node, beside wharf-runs' canonical() over the same card (a key order or escape that differs refuses every land)
BS_PY="$B/../../wharf-runs/bin/boardsign.py"
if [ -f "$BS_PY" ] && command -v node >/dev/null 2>&1; then
  js=$(node -e 'const s = require("fs").readFileSync(process.argv[1], "utf8");
const m = /B\.landYes = function \(c, at, id\) \{([\s\S]*?)\n  \};/.exec(s);
if (!m) { console.log("no B.landYes in board.js"); process.exit(0); }
const f = new Function("c", "at", "id", m[1]);
process.stdout.write(JSON.stringify(f({ branch: "claude/x/2026-11-24-caf\u00e9", head: "a".repeat(40), pr: "7", slug: "o/r" }, 1795000000, "id-0001")));' "$B/board.js")
  py=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import boardsign as b
print(b.canonical({"v": 1, "kind": "land", "repo": "o/r", "branch": "claude/x/2026-11-24-caf\u00e9", "pr": 7, "head": "a" * 40, "id": "id-0001", "at": 1795000000}).decode("utf-8"))' "$(dirname "$BS_PY")")
  check "$js" "$py" "the page signs boardsign's canonical bytes (B.landYes under node, canonical() in python)"
else
  echo "  skip the canonical-bytes case: no wharf-runs boardsign.py or no node here"
fi

echo "settled questions: an ended branch's ask, a demo folder, and the answer only a signed road takes (board-dead-reopened-asks)"
python3 "$TD/ended_ask_cases.py" "$T" "$B" || fails=$((fails+1))
echo "idea capture on the board and CLI (idea-entry S17)"
if [ -f "$B/../../sextant/bin/sparks" ]; then python3 "$TD/idea_capture_cases.py" "$T" "$B" || fails=$((fails+1))
else echo "  SKIP idea capture cases: sextant's sparks is not in this tree"; fi
echo "the composer's recordings on the local server (idea-entry S9)"
if [ -f "$B/../../sextant/bin/sparks" ]; then python3 "$TD/idea_audio_cases.py" "$T" "$B" || fails=$((fails+1))
else echo "  SKIP idea audio cases: sextant's sparks is not in this tree"; fi
echo "the single-draft composer (idea-entry S18)"
if command -v node >/dev/null 2>&1; then python3 "$TD/idea_composer.py" || fails=$((fails+1))
  python3 "$TD/idea_voice.py" || fails=$((fails+1))
else echo "  SKIP the single-draft lifecycle: no node"; fi
echo "the composer's start word (idea-entry S19)"
if [ -f "$B/../../sextant/lib/startword.py" ] && command -v node >/dev/null 2>&1; then python3 "$TD/idea_word_cases.py" "$T" "$B" || fails=$((fails+1))
else echo "  SKIP the start word's read-back: no sextant here, or no node"; fi
echo "board inbox delivery before pruning (idea-start S25)"
python3 "$TD/board_deliver_cases.py" "$T" "$B" || fails=$((fails+1))

echo
skipped=$(grep -q "^SKIP" "$T/frames.out" && echo " (the render cases skipped: $(sed -n "s/^SKIP //p" "$T/frames.out" | head -1))")
[ "$fails" = 0 ] && echo "test_board: all passed$skipped" || { echo "test_board: $fails failed"; exit 1; }
