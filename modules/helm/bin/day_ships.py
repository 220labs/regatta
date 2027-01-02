"""The daily report's ships (docs/daily-report-2026-12-28.md, part D): what a day's landings belong to.

A landing was joined to `plan.json` ships alone, and ships live in Course docs now, so all 592 landings of a week read
"loose" (2026-12-28). A done step's `status:` names its branch, which joins a landing to its step; a branch whose stamp
has not landed yet joins by its topic, `<doc slug>-s<N>`. What no ship claims is a bug fix, upkeep, or an orphan.

Pure over what helm_render hands it (rows already fenced and scrubbed), but for merged_since, which reads GitHub.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time

import helmlib

STAMP_BRANCH = re.compile(r"\bclaude/[^\s`,;)]+")
STEP_TOPIC = re.compile(r"^(?P<slug>.+?)-s(?P<n>\d+)(?:-.*)?$")
DATE_HEAD = re.compile(r"^\d{4}-\d{2}-\d{2}-")
DATE_TAIL = re.compile(r"-\d{4}-\d{2}-\d{2}$")
LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
VERDICT = re.compile(r"^\**Verdict:?\**:?\s*(?:(?:firm|evolved|new|kept|rejected)\b\s*[—–:-]\s*)?(?P<said>.+)$", re.M)
# keel_parse keeps a goal's newest Measured date alone; the words after `G<n>` are the result
MEASURED = re.compile(r"^\s*>\s*\*\*Measured,\s*(?P<date>\d{4}-\d{2}-\d{2}):?\*\*:?\s*(?P<g>G\d+)\b\s*[=:—–-]*\s*(?P<said>.+)$", re.M)
# backlog_start's name for a doc's step: `bl-<doc>-<step>-<hash>`, with `doc-` before a doc named `idea-v<number>…`
BACKLOG = re.compile(r"^bl-(?!bug-|todo-)(?:doc-(?=idea-v[0-9]))?")
# a fix by its branch (backlog_start's `bl-bug-<issue>-…`, a topic that says fix) or by its title's own words
FIX_TOPIC = re.compile(r"^bl-bug-|(?:^|-)(?:bug|fix|fixes|hotfix|regression|main-red)(?:-|$)")
FIX_TITLE = re.compile(r"\b(?:fix(?:e[sd])?|bug|regression|hotfix)\b", re.I)
# records and settings: nothing a person would call built. Never a module's name (`sextant:`, `aurora:`): it heads features too
UPKEEP_TITLE = re.compile(r"^(?:docs?|todo|config|rules?|traps?|release|evolve|dream|voice|changelog|seed|handoff|evidence)\b[^:]{0,40}:", re.I)
UPKEEP_TOPIC = re.compile(r"^(?:(?:ev\d+|dream|tidy|digest)(?:-|$)|(?:evolve|sextant|aurora|release|publish)(?:-w?\d|-pass|-weekly|$))")
PAGES_MAX = 30        # merged_since's first read of a week; each later one is a page or two
PRS_OLD = 2 * 3600    # GitHub not read for this long is an outage, not a pass between two reads
IMPACT_MAX = 4
NEAR = 36 * 3600      # a stamp is its day's noon: a landing by the end of the next day is the step's own
STEP_MIN_PREFIX = 6   # a slug shorter than this claims no topic by its start alone


def plain(text, n=220):
    """Markdown TEXT as one line a page shows: a link's words without its address, no marks, cut at a word."""
    s = LINK.sub(r"\1", str(text or ""))
    s = re.sub(r"\s*\(\s*\)", "", re.sub(r"[*`]", "", s))
    return helmlib.clip(re.sub(r"\s+", " ", s).strip(), n)


def topic_of(branch):
    return DATE_HEAD.sub("", str(branch or "").rsplit("/", 1)[-1])


def slug_of(rel):
    """A doc path's slug: its file's name without the date it ends in."""
    return DATE_TAIL.sub("", re.sub(r"\.md$", "", str(rel).rsplit("/", 1)[-1]))


def doc_record(parsed, title, text, sid, name, repo, rel, noon, scrub):
    """One Course doc as a ship: its steps with their stamps and branches, its goals, and the words that say what it
    brings (the title's second half, else its Verdict). None for a doc with no step."""
    steps = [s for s in parsed.get("steps") or () if s.get("status") != "superseded"]
    if not steps:
        return None
    dates, measured = parsed.get("measured") if isinstance(parsed.get("measured"), dict) else {}, {}
    for m in MEASURED.finditer(text or ""):
        if dates.get(m.group("g")) == m.group("date"):
            measured[m.group("g")] = m.group("said")
    head = re.sub(r"\s*\((?:design|proposal|research|plan|digest)\b[^)]*\)\s*$", "", str(title or ""))
    tail = re.split(r"\s+[—–]\s+", head, maxsplit=1)
    said = VERDICT.search(text or "")
    brings = tail[1] if len(tail) > 1 else (said.group("said") if said else "")
    out_steps = []
    for s in steps:
        stamp = str(s.get("status_text") or "")
        br = STAMP_BRANCH.search(stamp)
        out_steps.append({"id": s["id"], "title": scrub(plain(s.get("what"), 120)), "status": s.get("status"),
                          "stamp": noon(stamp) if s.get("status") == "done" else None,
                          "why": scrub(plain(stamp, 160)) if s.get("status") == "blocked" else None,
                          "branch": br.group(0) if br else None})
    impact = []
    for g in (parsed.get("goals") or ())[:IMPACT_MAX]:
        got = measured.get(g.get("id"))
        impact.append({"metric": scrub(plain(g.get("metric"), 90)), "today": scrub(plain(g.get("today"), 110)),
                       "target": scrub(plain(g.get("target"), 110)), "measured": scrub(plain(got, 110)) if got else None})
    st = parsed.get("status") or {}
    decided = st.get("decisions")
    return {"sid": sid, "name": name, "repo": repo, "rel": rel, "slug": slug_of(rel), "steps": out_steps, "impact": impact,
            "brings": scrub(plain(brings, 260)), "verdict": scrub(plain(said.group("said"), 260)) if said else "",
            "decisions": decided[0] if isinstance(decided, (list, tuple)) and decided else None,
            "started": noon(st.get("handed_over")) or noon(st.get("first_answer")) or noon(rel)}


class Index:
    """Which ship and step a landing is: by the branch a step's stamp names, then by the topic a step's branch is given."""

    def __init__(self, records):
        self.ships = {r["sid"]: r for r in records}
        self.by_branch, self.by_slug, claims = {}, {}, {}
        for r in records:
            self.by_slug.setdefault((r["repo"], r["slug"]), r)
            for s in r["steps"]:
                if s["branch"]:
                    # a branch that built several steps of one doc: the landing's group lists them all
                    claims.setdefault((r["repo"], s["branch"]), {}).setdefault(r["sid"], (r, []))[1].append(s["id"])
        for (repo, branch), docs in claims.items():   # two docs stamp one branch: it is the one's whose name it carries, else the first's
            topic = BACKLOG.sub("", topic_of(branch)) + "-"
            self.by_branch[(repo, branch)] = max(docs.values(), key=lambda d: len(d[0]["slug"]) if topic.startswith(d[0]["slug"] + "-") else 0)

    def find(self, repo, branch):
        """(record, [step ids]) or (None, [])."""
        hit = self.by_branch.get((repo, branch))
        if hit:
            return hit
        topic = BACKLOG.sub("", topic_of(branch))
        m = STEP_TOPIC.match(topic)
        r = self.by_slug.get((repo, m.group("slug"))) if m else None
        if r:
            sid = "S" + m.group("n")
            return r, [sid] if any(s["id"] == sid for s in r["steps"]) else []
        parts = topic.split("-")
        for n in range(len(parts), 0, -1):   # `<slug>-redo`, `<slug>-followup`: the longest doc slug it starts with
            slug = "-".join(parts[:n])
            if len(slug) >= STEP_MIN_PREFIX and "-" in slug and (repo, slug) in self.by_slug:
                return self.by_slug[(repo, slug)], []
        return None, []


    def ends(self, repo, branch, ids, at):
        """Those of IDS, the steps find() gave BRANCH, whose landing AT is theirs: a step whose stamp names a branch ends with
        that branch alone, another only near its stamp. A follow-up weeks on moves no finished ship's end."""
        r, _ = self.find(repo, branch)
        steps = {s["id"]: s for s in r["steps"]} if r else {}
        return [i for i in ids if i in steps and (steps[i]["branch"] == branch if steps[i]["branch"]
                                                  else not steps[i]["stamp"] or abs(at - steps[i]["stamp"]) <= NEAR)]


def kind_of(branch, title):
    """`fix`, `upkeep` or None for a landing no ship claims."""
    topic = topic_of(branch)
    if FIX_TOPIC.search(topic):
        return "fix"
    if UPKEEP_TOPIC.search(topic) or UPKEEP_TITLE.search(str(title or "")):
        return "upkeep"
    return "fix" if FIX_TITLE.search(str(title or "")) else None


def halted(entries):
    """{branch: (when, why)} of the landings that stopped and have not landed since, from the lander's log (common.autofinished)."""
    out = {}
    for e in entries:
        try:
            at = dt.datetime.fromisoformat(e["ts"]).timestamp()
        except (KeyError, ValueError):
            continue
        if e.get("outcome") == "stopped":
            out[e.get("branch") or ""] = (at, e.get("detail") or "")
        elif e.get("outcome") in ("launched", "landed"):
            out.pop(e.get("branch") or "", None)
    return out


def _bare(row):
    return {k: v for k, v in row.items() if not k.startswith("_")}


def sort_day(rows, index, plan_ships, finished, clock):
    """(groups, fixes, upkeep, orphans) of one window's landed ROWS. A row carries `_branch` and `_title`; PLAN_SHIPS is
    {ship id: {name, url, repo, done, of}} for `plan.json` ships; FINISHED the window's stamped steps with no landing
    seen, [(ts, ship id, step id, title)]; CLOCK(ts) its shown time. Rows keep their order, newest first."""
    groups, fixes, upkeep, orphans = {}, [], [], []

    def group(sid):
        if sid not in groups:
            r = index.ships.get(sid)
            meta = plan_ships.get(sid) or {}
            if r:
                live = r["steps"]
                meta = {"name": r["name"], "url": r.get("url"), "repo": r["repo"],
                        "done": sum(s["status"] == "done" for s in live), "of": len(live)}
            groups[sid] = {"id": sid, "name": meta.get("name") or sid, "url": meta.get("url"), "repo": meta.get("repo"),
                           "done": meta.get("done"), "of": meta.get("of"),
                           "finished": bool(meta.get("of")) and meta.get("done") == meta.get("of") and meta.get("clean", True), "steps": [], "_t": 0}
        return groups[sid]

    def add(sid, step, title, ts, shown, pr, repo):
        g = group(sid)
        g["_t"] = max(g["_t"], ts)
        row = next((s for s in g["steps"] if step and s["step"] == step), None)
        if row is None:
            row = {"step": step, "title": title, "t": shown, "prs": [], "repo": repo}
            g["steps"].append(row)
        if pr and pr not in row["prs"]:
            row["prs"].append(pr)

    for row in rows:
        pr = {"what": row.get("what"), "url": row.get("url")}
        if row.get("ship"):
            r = index.ships.get(row["ship"])
            ids = row.get("_steps") or []
            titles = {s["id"]: s["title"] for s in r["steps"]} if r else {}
            for step in ids or [None]:
                add(row["ship"], step, titles.get(step) or row.get("_title") or row.get("step"), row["_t"], row.get("t"), pr, row.get("repo"))
            continue
        kind = kind_of(row.get("_branch"), row.get("_title"))
        shown = dict(_bare(row), title=row.get("_title") or row.get("step"))
        if kind == "fix":
            fixes.append(shown)
        elif kind == "upkeep":
            upkeep.append(shown)
        else:
            orphans.append(dict(shown, why="no Course doc names this branch"))
    for ts, sid, step, title in finished:
        if sid in index.ships or sid in plan_ships:
            if not any(s["step"] == step for s in group(sid)["steps"]):
                add(sid, step, title, ts, clock(ts), None, group(sid)["repo"])
    out = sorted(groups.values(), key=lambda g: -g["_t"])
    for g in out:
        g["steps"].sort(key=lambda s: int(re.sub(r"\D", "", s["step"] or "") or 0))
        g.pop("_t")
    return out, fixes, upkeep, orphans


def blocked_rows(records):
    return [{"id": r["sid"], "ship": r["name"], "repo": r["repo"], "step": s["id"], "title": s["title"], "why": s["why"]}
            for r in records for s in r["steps"] if s["status"] == "blocked"]


def timeline(r, at):
    """R's steps in the order they landed, AT(step) its time."""
    return sorted(({"step": s["id"], "title": s["title"], "at": at(s)} for s in r["steps"] if at(s)), key=lambda x: x["at"])


def _charted(goals):
    try:
        import day_figures
        return [dict(g, chart=day_figures.chart(g)) for g in goals]
    except Exception:   # noqa: BLE001  # cq: broad-except a goal that will not chart is shown in its words
        return goals


def finished_card(r, ended, prs, cost, branches=(), steps_at=()):
    """The full-width card of a ship every step of which is done: R its record, ENDED its last step's time. BRANCHES: the
    landed ones beside its steps' own; the day job prices them all on every machine (day_brief.collect). STEPS_AT: timeline()."""
    days = (ended - r["started"]) / 86400 if r.get("started") and ended > r["started"] else None
    return {"id": r["sid"], "name": r["name"], "url": r.get("url"), "repo": r["repo"], "brings": r["brings"] or r["verdict"],
            "steps": [len(r["steps"]), len(r["steps"])], "days": round(days, 1) if days is not None else None,
            "prs": prs, "cost": round(cost, 4) if cost else None, "decisions": r["decisions"], "impact": _charted(r["impact"]), "timeline": list(steps_at),
            "started": r.get("started"), "repos": [r["repo"]],
            "branches": [[r["repo"], b] for b in sorted({s["branch"] for s in r["steps"] if s["branch"]} | set(branches))]}


def plan_card(sid, meta, tasks, repo_of):
    """The same card for a `plan.json` ship, REPO_OF(task) its repo's name: it holds no goals and no words on what it brings but its steps' own."""
    cost = sum(float(t["cost"]) for t in tasks if isinstance(t.get("cost"), (int, float)))
    at = [float(t[k]) for t in tasks for k in ("started", "built_at", "ended", "updated") if isinstance(t.get(k), (int, float))]
    return {"id": sid, "name": meta["name"], "url": meta["url"], "repo": meta["repo"],
            "brings": helmlib.clip("; ".join(plain(t.get("title"), 90) for t in tasks if t.get("title")), 260),
            "steps": [len(tasks), len(tasks)], "days": round((max(at) - min(at)) / 86400, 1) if at else None,
            "prs": len({t["branch"] for t in tasks if t.get("branch")}), "cost": round(cost, 4) if cost else None, "decisions": None, "impact": [],
            "timeline": sorted(({"step": str(t.get("id") or ""), "title": plain(t.get("title"), 120), "at": float(t.get("built_at") or t.get("ended") or t.get("updated"))}
                                for t in tasks if isinstance(t.get("built_at") or t.get("ended") or t.get("updated"), (int, float))), key=lambda x: x["at"]),
            "started": min(at) if at else None, "repos": sorted({repo_of(t) for t in tasks} - {""}),
            "branches": [list(x) for x in sorted({(repo_of(t), t["branch"]) for t in tasks if t.get("branch")})]}


def _merged_page(slug, page):
    helmlib._common()   # the core's import puts gh back to the host's own login (tests/gh_core.py); none is an ImportError
    r = subprocess.run([os.environ.get("HELM_GH") or "gh", "api", "repos/%s/pulls?state=closed&sort=updated&direction=desc&per_page=100&page=%d" % (slug, page),
                        "--jq", "[.[]|{number,title,url:.html_url,headRefName:.head.ref,mergedAt:.merged_at,updatedAt:.updated_at,author:{login:.user.login}}]"],
                       capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise RuntimeError("gh api exit %d" % r.returncode)
    rows = json.loads(r.stdout or "[]")
    if not isinstance(rows, list):
        raise ValueError("no list")
    return [p for p in rows if isinstance(p, dict) and p.get("number")]


def read_at(top):
    """When repo_prs last had GitHub's answer for TOP: it hands out its cache for a day while GitHub does not answer. None: never kept."""
    try:
        return float(json.loads(helmlib.pr_cache_path(top).read_text(encoding="utf-8"))["t"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def mark_unread(days, reads, now, more=()):
    """`prs_unread` on each day whose landings may be short: GitHub's last answer for a repo with landings in the week,
    READS {repo: when}, came before the day ended, or over PRS_OLD ago on the running one. MORE: repos where only other
    people merged this week; one we only sent to counts as well."""
    busy = {r.get("repo") for d in days for k in ("landed", "sent") for r in d.get(k) or ()} | set(more)
    last = min([t for repo, t in reads.items() if repo in busy and t is not None], default=None)
    for d in days:
        if last is not None and last < min(d["ends"], now - PRS_OLD):
            d["prs_unread"] = d["sent_unread"] = True


def merged_since(top, prs, since):
    """(every pull request merged since SINCE, as repo_prs' rows, when GitHub was read); None where PRS (repo_prs' answer) already reaches back
    that far, or GitHub cannot be read. repo_prs holds the newest PR_RECENT by creation, three days of a busy repo, so a
    PR open longer than that vanished from the week as it landed. Read by update time and kept: a later pass asks for
    what moved since the last one."""
    ended = [p for p in prs or () if str(p.get("state") or "").upper() != "OPEN"]
    if os.environ.get("PLAN_NO_GH") or len(prs or ()) < helmlib.PR_RECENT or not ended or helmlib.guarded(str(top)):
        return None
    m = re.match(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/\d+$", str(ended[0].get("url") or ""))
    if not m:
        return None
    f = helmlib.pr_cache_path(top)
    f = f.with_name(f.stem + ".merged.json")
    now = time.time()
    try:
        kept = json.loads(f.read_text(encoding="utf-8"))
        if not (isinstance(kept["rows"], list) and kept["from"] <= since and all("author" in p for p in kept["rows"])):
            kept = None   # rows from before authors were read are read again
    except (OSError, ValueError, KeyError, TypeError):
        kept = None
    if kept and now - kept["t"] < helmlib.PR_TTL:
        return kept["rows"], kept["t"]
    # 5 minutes of overlap: a page's update times are GitHub's clock, the kept time this host's
    until = max(since, kept["t"] - 300) if kept else since
    rows = {p["number"]: p for p in (kept or {}).get("rows") or ()}
    try:
        for page in range(1, PAGES_MAX + 1):
            got = _merged_page(m.group(1), page)
            rows.update({p["number"]: dict(p, state="MERGED") for p in got if p.get("mergedAt")})
            if len(got) < 100 or (helmlib._iso_ts(got[-1].get("updatedAt")) or 0) < until:
                break
        else:
            print("helm board: a week of merges did not fit %d pages" % PAGES_MAX, file=sys.stderr)
            return None   # a short list would read as the whole
    except (ImportError, OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        return (kept["rows"], kept["t"]) if kept and now - kept["t"] < helmlib.PR_STALE else None
    out = sorted((p for p in rows.values() if (helmlib._iso_ts(p.get("mergedAt")) or 0) >= since), key=lambda p: -int(p["number"]))
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + ".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps({"t": now, "from": since, "rows": out}), encoding="utf-8")
        tmp.replace(f)
    except OSError:   # cq: silent-handler an unkept answer is read again next pass
        pass
    return out, now
