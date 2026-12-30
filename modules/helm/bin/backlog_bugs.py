"""The bugs' own weekly line (backlog-flow S5, docs/backlog-flow-2026-12-18.md, R12 and R14).

A bug start is charged what a landed fix measures, against `helm/bug-week-list-usd`, a line apart from the steps'
envelope and split among the projects that have bugs by `helm/backlog-project-share`'s weights.

  price    the median landed fix of the usage records (read_price), FIX_PRIOR until FIX_MIN are read. refresh_price
           reads them once a day on the starter's host: a fix branch's cost in every host's day files (lighthouse's
           `fix_costs`), only where a landing of it is in them and its pull request merged
  a day    the unattended starts follow the desk's count of takeable filings, its 7-day mean rounded up, up to
           the line's own day, rounded up too; a count that is absent or old starts none. An owner's approve meets the
           line alone
  leads    by sightings, then by the bugs on their file that could ride (lead_key)
  label    `ops:auto` on the pull request of each bug run (label_prs): at once for a bug that wore no `ops:takeable` at its
           start, and a day after it is first seen for one that did, since the desk labels those of the bugs it follows
"""
import json
import math
import os
import re
import statistics
from collections import Counter

import backlog as b

DAY = 86400
WEEK = 7 * DAY
FIX_PRIOR = 35.0          # list dollars: three landings measured on 2026-12-18
FIX_MIN = 10              # landed fixes read before their median is the price
FIX_DAYS = 30             # days of usage records a price is read from
COUNT_AGE = 2 * DAY       # a desk count older than this is unread: the desk counts hourly
LAND_WAIT = DAY           # what `ops land`, hourly, has to link and label the pull request of a bug the desk follows
PR_ROWS = 2000            # pull requests a listing asks for: two months of them on 2026-12-26, read in 9 s
HELD_WHY = "held: it starts on your approve alone"
LATENT_WHY = "latent: it rides on a fix of its file, and never leads one"
PACKED = ("xs", "s")      # the sizes a start may carry as riders


def price_path(common):
    return common.CONFIG / "state" / "helm" / "backlog-fix-price.json"


def read_price(common):
    """(list dollars a bug start is charged, landed fixes read)."""
    d = b.read_json(price_path(common))
    n, usd = (d.get("n"), d.get("median")) if isinstance(d, dict) and d.get("version") == 1 else (None, None)
    if not b._nonneg_int(n):
        return FIX_PRIOR, 0
    return (float(usd), n) if n >= FIX_MIN and b._nonneg(usd) and usd > 0 else (FIX_PRIOR, n)


def gh_prs(root, state, fields, limit):
    """The newest LIMIT pull requests of ROOT's own branches as rows, or None where GitHub did not answer."""
    if os.environ.get("PLAN_NO_GH"):
        return None
    gh = os.environ.get("HELM_BACKLOG_GH") or "gh"
    text = b.run([gh, "pr", "list", "--state", state, "--limit", str(limit), "--json", fields + ",isCrossRepository"], root)
    try:
        rows = json.loads(text) if text is not None else None
    except (ValueError, RecursionError):
        return None
    return [r for r in rows if isinstance(r, dict) and r.get("isCrossRepository") is False] if isinstance(rows, list) else None


def refresh_price(common, roots, now):
    """Read the landed fixes of ROOTS (the checkouts bugs are fixed in) once a day into price_path. A read that does not
    answer leaves the last price standing and is asked again next pass; a repo whose pull requests do not read is left out,
    and one that finds too few keeps a price measured before. None, or what it could not do."""
    old = b.read_json(price_path(common))
    if isinstance(old, dict) and isinstance(old.get("at"), (int, float)) and 0 <= now - old["at"] < DAY:
        return None
    if not roots:
        return "no repo has a bug"
    ops = b.load_peer("ops")
    reader = getattr(getattr(ops, "ops_land", None), "fix_costs", None)
    costs = reader(ops.OPS, now - FIX_DAYS * DAY) if callable(reader) else None
    if costs is None:
        return "the usage records did not read"
    reads = [gh_prs(root, "merged", "headRefName", PR_ROWS) for root in sorted(roots)]
    if all(rows is None for rows in reads):
        return "the merged pull requests did not read"
    merged = {r.get("headRefName") for rows in reads for r in rows or []}
    got = [usd for branch, (usd, landing) in costs.items() if landing and usd > 0 and branch in merged]
    whys = ["the merged pull requests of %d of %d repos did not read" % (reads.count(None), len(reads))] if None in reads else []
    new, (usd, n) = {"n": len(got), "median": round(statistics.median(got), 2) if got else None}, read_price(common)
    if len(got) < FIX_MIN <= n:   # records that lost some fixes measure nothing: no cheaper prior for it
        new = {"n": n, "median": usd}
        whys.append("only %d landed fixes read; the last price stands" % len(got))
    p = price_path(common)
    tmp = p.with_name(".%s.%d.tmp" % (p.name, os.getpid()))
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(dict(new, version=1, at=now)) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        whys.append("the price file did not write")
    return "; ".join(whys) or None


def shares(items, limits):
    """{project: its part of the bugs' line}, among the projects with an open bug alone."""
    have = {i["project"] for i in items if i["kind"] == "bug"}
    return b.split(sorted(have), have, limits, float(limits["bug-week-list-usd"]))


def inflow(counts, now):
    """{project: takeable bugs filed a day} of COUNTS, the desk's newest row a repo ({project: (ts, filed in 7 days)})."""
    return {p: n / 7 for p, (ts, n) in counts.items() if b._nonneg_int(n) and -3600 <= now - ts <= COUNT_AGE}


def road(i):
    """The road bug I starts by: the owner's "approve", one the desk's label overtook too, else the "desk"'s."""
    return "desk" if i.get("takeable") and i.get("approval") != "approve" else "approve"


def start_row(i):
    """What bug I's row in the start record says of its road: a day's count takes the desk's alone, and the desk may
    follow one that wore its label whatever the road (label_prs)."""
    return {"road": road(i), "takeable": bool(i.get("labelled_takeable"))}


class Line:
    """What is left of the bugs' line: a week's charges against each project's share and the WEEK's whole, since a share
    is split among the projects with a bug open now, a day's unattended starts against its takeable inflow. STARTED: the start record; a row
    left `attempting` may have run, so it is charged, and one from before S5 (no `road`) had a size's prior on it, so it
    is charged the PRICE at least."""

    def __init__(self, share, price, flow, started, now, week):
        self.share, self.price, self.flow, self.week = share, price, flow, week
        self.spent, self.day = Counter(), Counter()
        for r in started:
            if r.get("kind") != "bug" or r["at"] <= now - WEEK:
                continue
            cost = float(r.get("cost_list") or (price if r.get("state") == "attempting" else 0))
            if cost and not r.get("road"):
                cost = max(cost, price)
            self.spent[r.get("project")] += cost
            if cost and r["at"] > now - DAY and r.get("road") != "approve":
                self.day[r.get("project")] += 1

    def left(self, project):
        return min(self.share.get(project, 0) - self.spent[project], self.week - sum(self.spent.values()))

    def cap(self, project):
        """The unattended starts a day PROJECT may make, or None where the desk's count is unread."""
        if project not in self.flow:
            return None
        return min(math.ceil(self.flow[project]), math.ceil(self.share.get(project, 0) / 7 / self.price - 1e-9))

    def free(self, project):
        """The unattended starts PROJECT may make now: the Sailing next slots its bugs may hold."""
        left = math.floor(self.left(project) / self.price + 1e-9)
        return max(0, min((self.cap(project) or 0) - self.day[project], left))

    def refuse(self, i):
        p = i["project"]
        if float(i["est"]["cost_list"] or 0) > self.left(p) + 1e-9:
            return "the bugs' weekly line is spent (helm/bug-week-list-usd)"
        if road(i) == "approve":
            return None   # the owner's approve: the line holds it, no day's count
        cap = self.cap(p)
        if cap is None:
            return "the desk's count of takeable filings is unread: no unattended bug start"
        if self.day[p] >= cap:
            return "the day's bug starts are taken (%d: the takeable filings' 7-day mean, up to helm/bug-week-list-usd)" % cap
        return None

    def move(self, i, sign):
        """Charge item I's start (SIGN 1), or give it back (-1)."""
        self.spent[i["project"]] += sign * float(i["est"]["cost_list"] or 0)
        self.day[i["project"]] += sign * (road(i) == "desk")


def line_of(doc, started, now):
    """The Line of build()'s raw DOC; one with no `bug_line` starts no bug."""
    d = doc.get("bug_line") or {}
    return Line(d.get("share") or {}, d.get("price") or FIX_PRIOR, d.get("inflow") or {}, started, now, d.get("week") or 0)


def rides_latent(r):
    """Whether latent bug R may ride by its own state: the source's judgement, no word or hold of the Course on it."""
    return bool(r.get("latent")) and not r.get("latent_why") and not r.get("decisions") and r.get("blocked_why") == LATENT_WHY


def mates(items):
    """{id(bug): the other open bugs on its first file that could ride with it}."""
    on = {}
    for r in items:
        if r["kind"] == "bug" and not r["at_sea"] and not r.get("failed_attempt") and r.get("size") in PACKED \
                and r.get("issue_auto") == r.get("issue_reversible") == "yes" \
                and (rides_latent(r) or r.get("takeable") and not r["blocked"]):
            for f in set(r.get("where_files") or []):
                on.setdefault((r["project"], f), set()).add(id(r))
    return {id(i): len(on.get((i["project"], i["where_files"][0]), set()) - {id(i)})
            for i in items if i["kind"] == "bug" and i.get("where_files")}


def lead_key(i, near):
    """R14's order of the leads: the most sightings first, then the most riders on its file (NEAR, mates()')."""
    return (-(i.get("sightings") or 0), -near.get(id(i), 0)) if i["kind"] == "bug" else (0, 0)


def label_prs(started, roots, label, now):
    """Put `ops:auto` on the pull request of each bug run of the last week in STARTED (LABEL, the starter's GitHub write:
    None when it held), a later one on the same branch too. One of a bug that wore `ops:takeable` at its start (`takeable`) is left to
    `ops land` for LAND_WAIT: before land links it, the desk's cap would count the bug and its pull request both; one the
    desk does not follow after all is labelled then, a pull request first seen on the week's last day too. A row from
    before S5 names no `takeable` and waits too. Oldest first: a row keeps the newest number settled, so none is written
    twice, and one left for a later pass holds the branch's newer ones. How many were settled; an unread listing or a
    refused write is tried again next pass."""
    owed, done = {}, 0
    for r in started:
        if r.get("kind") == "bug" and r.get("branch") and r.get("pr_seen", r["at"]) > now - WEEK \
                and r.get("state") in ("started", "attempting") and roots.get(r.get("project")):
            owed.setdefault(roots[r["project"]], {})[r["branch"]] = r
    for root, rows in sorted(owed.items()):
        for pr in reversed(gh_prs(root, "all", "number,headRefName,labels,url,state", PR_ROWS) or []):   # gh: newest first
            r = rows.get(pr.get("headRefName"))
            slug = re.fullmatch(r"https://[^/]+/([\w.-]+/[\w.-]+)/pull/\d+", str(pr.get("url") or ""))
            if r is None or not slug or type(pr.get("number")) is not int or pr.get("state") == "CLOSED" \
                    or pr["number"] <= r.get("pr_label", 0):
                continue
            has = any(isinstance(x, dict) and x.get("name") == "ops:auto" for x in pr.get("labels") or [])
            if r.get("takeable", not r.get("road")) and not has and now - r.setdefault("pr_seen", now) < LAND_WAIT:
                del rows[pr["headRefName"]]
            elif has or label("POST", "repos/%s/issues/%d/labels" % (slug.group(1), pr["number"]), {"labels": ["ops:auto"]}) is None:
                r["pr_label"], done = pr["number"], done + 1
            else:
                del rows[pr["headRefName"]]
    return done
