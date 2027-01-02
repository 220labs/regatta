"""A confidential scope's daily report: its week in the shape of the shared Reports (docs/daily-report-v3-2026-12-29.md,
part D), over what scope_reports' bounded readers read inside the scope.

The rows, the ships and the sorting are the shared board's own functions (helm_render, day_ships, day_brief); this file
joins them and never reads a repo itself. What a reader could not read is said (`prs_unread`, `docs_unread`, `answers_unread`, a
resource `unread` with its why), never a zero. Everything kept between two passes lives in `day/` in the scope's own console/:
those functions keep their files under PLAN_CACHE_DIR, so private() points it there while they run.

Not in it: the asks and presses the shared page folds into its decisions (here they come from the docs' history
alone), other vendors' tokens, machines' cost, and a ship's prototype and diagram (draw()). Stdlib only, Python 3.9.
"""
import contextlib
import copy
import datetime as dt
import hashlib
import math
import os
import re
import sys
import time
from pathlib import Path

import day_brief
import day_ships
import helmlib
import scope_doc

DAY = "day"           # the folder in console/
KEPT_DAYS = "days.json"   # the week as last built, what the summary's job reads
DRAW_S = 10           # for the week's pictures: image files read from the scope's own disks
OTHERS = (("codex", "Codex"), ("agy", "Antigravity"))   # plumb's names of the vendors whose runs are not split by scope


class ScopeFence:
    """backlog's Fence held to one scope, over the registry the caller already read, and to that scope's CHECKOUTS: a
    link that leads out of them is hidden."""

    def __init__(self, c, reg, name, tops=()):
        import backlog

        class Read:   # the one registry read, handed on: a second one could tear
            def __getattr__(self, attr):
                return getattr(c, attr)

            def read_registry(self):
                return reg, False
        self._fence = backlog.Fence(Read(), scope=name)
        self._roots = [os.path.realpath(str(t)) for t in tops]

    torn = property(lambda self: self._fence.torn)
    blind = property(lambda self: self._fence.blind)

    def scrub(self, value):
        return self._fence.scrub(value)

    def source_hidden(self, path):
        real = os.path.realpath(str(path))
        return self._fence.source_hidden(path) or not any(real == r or real.startswith(r + os.sep) for r in self._roots)


def hides(fence):
    """Whether a raw text (a pull request's body, a picture's own words) names another confidential scope; None where the
    fence does not judge: then none is read (day_brief._hides, for one scope)."""
    return None if fence.torn or fence.blind else lambda text: fence.scrub(text) != text


def folder(console):
    """The scope's day folder, made 0700. A link at it or at console/ is refused, as the documents refuse one."""
    d = console / DAY
    for p in (console, d):
        if p.is_symlink():
            raise scope_doc.Refused("the scope's console folder is a link: nothing is kept through one")
        p.mkdir(mode=0o700, exist_ok=True)
        os.chmod(str(p), 0o700)
    return d


@contextlib.contextmanager
def private(console):
    """The shared readers' own files (PLAN_CACHE_DIR) in the scope's day folder while the block runs, each 0600."""
    d, was, mask = folder(console), os.environ.get("PLAN_CACHE_DIR"), os.umask(0o077)
    os.environ["PLAN_CACHE_DIR"] = str(d)
    try:
        yield d
    finally:
        os.umask(mask)
        if was is None:
            os.environ.pop("PLAN_CACHE_DIR", None)
        else:
            os.environ["PLAN_CACHE_DIR"] = was


def fence_key(reg, conf):
    """day_brief's key of the fence a kept word was written under: this registry's repos and its confidential scopes."""
    import helm_render as hr
    return hr._fence_key({"repos": sorted(reg.get("repos") or {})}, conf)


# ── the rows ──

def _plan_ships(days, mine, whole_plan, win_of, clean, tz):
    """The scope's plan.json ships on their DAYS: finished steps, and a card for each ship that finished. MINE: {ship: its
    tasks inside the scope}; WHOLE_PLAN: {ship: every task is}. ({ship: its meta}, {(repo, branch): (name, ship, step)})."""
    import helm_render as hr
    plan_ships, branch_map = {}, {}
    for sid, ts in mine.items():
        loose = [t for t in ts if t.get("skipper_record")]   # a skipper record's runs are loose spend, never finished steps
        ts = [t for t in ts if not t.get("skipper_record")]
        for t in ts:
            at, ends = t.get("built_at") or t.get("ended") or t.get("updated"), t.get("status") in helmlib.BUILT
            wi, repo = win_of(at) if ends else None, _repo_of(t)
            name = clean(t.get("topic") or sid)
            for br in (t.get("branch"), t.get("seeded_branch")):
                if br and sid:
                    branch_map[(repo, br)] = (name, sid, str(t.get("id") or ""))
            if wi is not None:
                days[wi]["finished"].append({"_t": float(at), "ship": name or None, "ship_id": sid or None, "step": str(t.get("id") or ""), "task": t.get("id"),
                                             "title": clean(t.get("title") or ""), "repo": t.get("repo"), "t": hr._hhmm(at, tz)})
                if sid:
                    days[wi]["ship_names"][sid] = name
        if not sid or loose or not ts:
            continue
        built = sum(t.get("status") in helmlib.BUILT for t in ts)
        plan_ships[sid] = {"name": clean(ts[0].get("topic") or sid), "url": None, "repo": _repo_of(ts[0]), "clean": whole_plan[sid], "done": built, "of": len(ts)}
        wi = win_of(max((float(t.get("built_at") or t.get("ended") or t.get("updated") or 0) for t in ts), default=0))
        if whole_plan[sid] and built == len(ts) and wi is not None:
            card = day_ships.plan_card(sid, plan_ships[sid], ts, _repo_of)
            card.update(brings=clean(card["brings"]), timeline=[dict(x, title=clean(x["title"])) for x in card["timeline"]])
            days[wi]["ships"].append(card)
            days[wi]["ships_done"] += 1
            days[wi]["ship_names"][sid] = card["name"]
    return plan_ships, branch_map


FOREIGN = "this scope's steps on a ship of another scope"


def foreign(tasks, judge):
    """{a ship's id: its token}, for each ship of TASKS whose own folder is not the scope's (one with none: any task's)."""
    ships, homes, out = {}, {}, {}
    for t in tasks:
        ships.setdefault(str(t.get("ship") or ""), []).append(t)
    for sid, ts in ships.items():
        home = ts[0].get("ship_repo")
        if home and home not in homes:
            homes[home] = judge({"_cwd": home, "repo": home}) == "mine"
        if sid and not (homes[home] if home else all(judge(t) == "mine" for t in ts)):
            out[sid] = "ship-" + hashlib.sha256(sid.encode()).hexdigest()[:8]
    return out


def _own_tasks(tasks, judge):
    """({ship: its tasks inside the scope}, {ship: whether every one is}). A foreign() ship keeps its topic and its id to
    itself, here and from the model: it is FOREIGN under its token."""
    ships, mine, whole, tokens = {}, {}, {}, foreign(tasks, judge)
    for t in tasks:
        ships.setdefault(str(t.get("ship") or ""), []).append((t, judge(t) == "mine"))
    for sid, ts in ships.items():
        kept, shown = [t for t, ours in ts if ours], tokens.get(sid, sid)
        if sid in tokens:
            kept = [dict(t, ship=shown, topic=FOREIGN) for t in kept]
        if kept:
            mine[shown], whole[shown] = kept, sid not in tokens and all(ours for _, ours in ts)
    return mine, whole


def without_foreign(doc, tokens):
    """DOC, the scope's cards and its Decide queue, with each ship of TOKENS (foreign()) FOREIGN under its token: its id
    where a field names a ship and in a card's key (`<kind>:<ship>/<step>`), its topic beside it."""
    if isinstance(doc, list):
        return [without_foreign(x, tokens) for x in doc]
    if isinstance(doc, str):
        kind, _, rest = doc.partition(":")
        sid, cut, tail = rest.partition("/")
        return "%s:%s/%s" % (kind, tokens[sid], tail) if cut and sid in tokens else doc
    if not isinstance(doc, dict):
        return doc
    out = {k: without_foreign(v, tokens) for k, v in doc.items()}
    for by, topic in (("plan_id", "plan"), ("ship_id", "ship")):
        if doc.get(by) in tokens:
            out[by] = tokens[doc[by]]
            if topic in doc:
                out[topic] = FOREIGN
    if isinstance(doc.get("plan_ids"), list):
        out["plan_ids"] = [tokens.get(i, i) for i in doc["plan_ids"]]
    return out


def fill(days, got, tasks, judge, clean):
    """DAYS (reports_view's empty windows) with the scope's rows. GOT: the readers' answers, None each where unread; TASKS:
    helm_render._report_tasks' rows of every ship; JUDGE: scope_doc.membership's; CLEAN: a line as the page may print it."""
    import helm_render as hr
    tz = hr._tz_info()

    def win_of(ts):
        return next((i for i, d in enumerate(days) if d["starts"] <= ts < d["ends"]), None) if isinstance(ts, (int, float)) and not isinstance(ts, bool) else None

    landings, spent, docs, answers = (got.get(k) for k in ("landings", "usage", "docs", "answers"))
    mine, whole_plan = _own_tasks(tasks, judge)   # a ship with a step of another scope's, or of the open repos', is never called finished
    covered = hr._covered_keys({t["doc"] for ts in mine.values() for t in ts if t.get("doc")})
    records = [dict(r) for r in (docs or {}).get("rows") or () if not hr._doc_covered(r["repo"], r["rel"], *covered)]
    index = day_ships.Index(records)
    plan_ships, branch_map = _plan_ships(days, mine, whole_plan, win_of, clean, tz)
    seen = [set() for _ in days]
    for a in sorted((answers or {}).get("rows") or (), key=lambda a: -a["at"]):   # newest first: an item answered twice shows the answer that stands
        wi = win_of(a["at"])
        if wi is not None and (a["repo"], a["rel"], a["item"]) not in seen[wi]:
            seen[wi].add((a["repo"], a["rel"], a["item"]))
            days[wi]["events"].append(hr._event_row(a["at"], a["who"], clean(a["rel"]), a.get("url"), a["item"], a["title"] or Path(a["rel"]).name, a["pick"], a["text"], tz))

    done, whole = hr.doc_steps_done(days[0]["starts"], None, records=records)
    for ts_s, sid, name, step, title in done:
        wi = win_of(ts_s)
        if wi is not None:
            days[wi]["finished"].append({"_t": float(ts_s), "ship": name, "ship_id": sid, "step": step, "task": step, "title": title, "repo": index.ships[sid]["repo"],
                                         "t": _day_word(ts_s, tz)})
            days[wi]["ship_names"][sid] = name

    def ship_of(repo, branch):
        if (repo, branch) in branch_map:
            name, sid, step = branch_map[(repo, branch)]
            return name, sid, step, [step] if step else []
        r, ids = index.find(repo, branch)
        return (r["name"], r["sid"], ", ".join(ids), ids) if r else (None, None, "", [])

    ship_cost = _spend(days, spent, win_of, ship_of, index)
    step_at, ship_prs, ship_brs = {}, {}, {}
    for row in (landings or {}).get("rows") or ():
        repo, br, at = row["repo"], row["branch"], row["at"]
        ship, wi = ship_of(repo, br), win_of(at)
        name, sid, _, ids = ship
        if sid in index.ships:
            ship_prs.setdefault(sid, set()).add(row.get("url") or row.get("number") or br)
            ship_brs.setdefault(sid, set()).add(br)
            for one in index.ends(repo, br, ids, at):
                step_at[(sid, one)] = max(at, step_at.get((sid, one), 0))
        if wi is None:
            continue
        if sid:
            days[wi]["ship_names"][sid] = name
        if row.get("title") is not None:
            shown = hr._landed_pr({"headRefName": br, "title": row["title"], "number": row.get("number"), "url": row.get("url")}, repo, at, ship, tz)
        else:
            shown = hr._landed_line({"branch": br, "outcome": row.get("outcome") or "launched", "detail": row.get("detail") or ""}, repo, at, ship, tz, row.get("number"))
        days[wi]["landed"].append(dict(shown, branch=br))
    for row in (landings or {}).get("stopped") or ():
        wi = win_of(row["at"])
        if wi is not None:
            days[wi]["stopped"].append(hr._stopped_row(row["at"], row["branch"], row["repo"], row["why"], row.get("url"), str, tz))
    for at in (landings or {}).get("others") or ():
        if win_of(at) is not None:
            days[win_of(at)]["others"] += 1
    sent = (landings or {}).get("sent")
    for row in sent or ():
        if win_of(row["at"]) is not None:
            days[win_of(row["at"])]["sent"].append(hr._sent_row(row, row["repo"], row["at"], tz))
    for d in days if sent is None else ():
        d["sent_unread"] = True
    for d in days if landings is None else ():
        d["prs_unread"] = True   # the page and the summary then say so: an unread day is no quiet one
    for d in days if answers is None else ():
        d["answers_unread"] = True
    hr._day_ships_safe(days, index, plan_ships, whole, step_at, ship_prs, ship_brs, ship_cost, win_of, tz)
    if docs is None:   # which ship a landing is, and what blocks one, are the docs' to say
        for d in days:
            d.update(docs_unread=True, groups=None, fixes=[], upkeep=[], orphans=[])
        days[-1]["blocked"] = None
    else:
        days[-1]["blocked"] = [dict(b, url=index.ships[b["id"]].get("url")) for b in day_ships.blocked_rows(records)]
    hr._settle(days)


def _repo_of(task):
    import helm_render as hr
    return hr.repo_name(task.get("repo")) or Path(str(task.get("repo") or "")).name


def _day_word(ts, tz):
    return dt.datetime.fromtimestamp(ts, tz).strftime("%b %d")


def _spend(days, spent, win_of, ship_of, index):
    """Each day's list dollars by ship, else by repo; {a doc ship's id: what it cost}, only for one begun inside the
    week: the usage read holds no older day, and a part of a cost is not its cost."""
    cost = {}
    for r in (spent or {}).get("rows") or ():
        repo, br, usd, wi = r.get("repo") or "", r.get("branch") or "", r["cost_list"], win_of(r["at"])
        name, sid, _, _ = ship_of(repo, br) if repo and br else (None, None, "", [])
        if sid in index.ships and (index.ships[sid].get("started") or 0) >= days[0]["starts"]:
            cost[sid] = cost.get(sid, 0.0) + usd
        if wi is None or usd <= 0:
            continue
        key = sid or ("repo:" + repo if repo else "loose")
        days[wi]["spend"][key] = round(days[wi]["spend"].get(key, 0.0) + usd, 4)
        if key != "loose":
            days[wi]["ship_names"][key] = name or repo
    for d in days if spent is not None else ():
        d.update(spend_source="usage", spend_pending=bool(spent.get("fenced")) or (spent.get("read_to") or 0) < d["ends"])
    return cost


# ── the resources ──

def resources(days, spent, ratio, attention, now, clock):
    """{date: {"attention", "infra", "tokens"}} in day-resources' shape. ATTENTION: day -> by_scope()'s answer."""
    return {d["date"]: {"attention": attention(d), "tokens": _tokens(d, spent, ratio, now, clock),
                        "infra": _unread("what the machines cost is not split by scope", usd=None, rows=[])} for d in days}


def _unread(why, **more):
    return dict({"state": "unread", "why": why}, **more)


def _tokens(day, spent, ratio, now, clock):
    """The scope's own usage rows of DAY: this host's, and those of a host whose files are fetched whole. One that pushes
    or exports its files leaves this scope's rows out of them, so beside such a host every day is a floor; so is a day
    past what every live host has collected (scope_reports._read_to), and one no file reaches is unread."""
    others = [{"vendor": v, "name": n, "tokens": None, "list": None, "eff": None, "runs": None, "state": "unread"} for v, n in OTHERS]
    gap = "%s: not split by scope" % " and ".join(n for _, n in OTHERS)
    rows = [r for r in (spent or {}).get("rows") or () if day["starts"] <= r["at"] < day["ends"]]
    read_to = (spent or {}).get("read_to") or 0
    if spent is None or (not rows and read_to <= day["starts"]):
        return _unread("the scope's usage rows %s" % ("did not read" if spent is None else "do not reach this day yet"))
    usd = sum(r["cost_list"] for r in rows)
    late, fenced = read_to < min(day["ends"], now), bool(spent.get("fenced"))
    # up, never down: the page takes this figure for the day only where it holds all of the day's own list price
    eff = math.ceil(usd * ratio * 1e4 - 1e-6) / 1e4 if isinstance(ratio, (int, float)) and not isinstance(ratio, bool) else None
    claude = {"vendor": "claude", "name": "Claude", "tokens": int(sum(r.get("tokens") or 0 for r in rows)), "list": round(usd, 2), "eff": eff,
              "runs": len({r.get("session") for r in rows}), "state": "partial" if late or fenced or eff is None else "ok"}
    said = []
    if late:
        said = ["Claude: " + ("this machine's own calls are not collected" if not read_to else "not every machine has collected this day" if read_to <= day["starts"]
                              else "counted up to %s" % clock(read_to))]
    said += ["Claude: other machines keep this scope's rows to themselves"] if fenced else []
    return {"state": "partial", "why": "; ".join(said + ([] if eff is not None else ["no cost ratio on file"]) + [gap]),
            "vendors": [claude] + others}


def by_scope(shared, name, marker, fence):
    """day -> the owner's minutes laid to scope NAME, from SHARED (day-resources' file): `attention.by_scope`,
    [{"scope", "min", "overhead"}], `min` with the day's overhead spread into it, `overhead` what the scope took in no one
    session. A file, a day, a split or a row that is not there is unread, never no time. A finished day keeps the split it
    was read with, so one read under another FENCE (the shared board's key of the registry) is marked `before`: the
    scope's repos may have been others then, and its minutes more or fewer."""
    kept = shared.get("days") if isinstance(shared, dict) and isinstance(shared.get("days"), dict) else {}

    def of(day):
        rec = kept.get(day["date"])
        part = rec.get("attention") if isinstance(rec, dict) else None
        if not isinstance(part, dict):
            return _unread("your time has not been read for this day")
        if part.get("state") not in ("ok", "partial") or not _number(rec.get("at", 0)):
            return _unread(str(part.get("why") or "your time did not read"))
        rows = part.get("by_scope")
        if not isinstance(rows, list):
            return _unread("this day's time is not split by scope")   # its sessions did not read, or it was counted before there was a split
        row = next((r for r in rows if isinstance(r, dict) and r.get("scope") in (name, marker)), None)
        if row is None or not _number(row.get("min")):
            return _unread("no minutes were laid to this scope")
        got = {"state": part["state"], "why": str(part.get("why") or ""), "active_min": row["min"], "overhead_min": row.get("overhead") if _number(row.get("overhead")) else None}
        if not fence or rec.get("fence") != fence:
            got.update(before=True, state="partial", why="; ".join(x for x in ("counted before the list of repos and scopes changed", got["why"]) if x))
        day_brief.floored([got], rec.get("at") or 0, day["ends"], _clock)
        return got
    return of


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


def _clock(ts):
    import helm_render as hr
    return hr._hhmm(ts, hr._tz_info())


def shared_resources():
    """day-resources' own file, as the shared board's day job keeps it on this host: numbers and fixed names alone."""
    return day_brief._json(day_brief._resources_file()) or {}


# ── the pictures ──

def draw(days, name, c, reg, key):
    """Each finished ship's picture, kept in the day folder for day_brief.put_figures: an image file its doc shows, no
    more. A diagram is drawn into keel's own cache and a prototype's screenshot by a Chrome that keeps its profile in
    the home, both open to every session, so day_figures gets the doc without its fences and no time for a Chrome.
    KEY: fence_key(), which put_figures reads them under."""
    ships = [s for d in reversed(days) for s in d["ships"] if str(s["id"]).startswith("doc:")]
    if not ships:
        return
    import day_figures
    import scope_reports
    was, out, until = day_brief._drawn(key), {}, time.time() + DRAW_S
    try:
        tops = scope_reports.own_tops(name, c, reg)
    except (OSError, ValueError):
        return   # a checkout that does not read: the pictures drawn before stand
    fence = ScopeFence(c, reg, name, [t for _, t, _ in tops])
    names = hides(fence)
    for s in ships if names else ():
        _, repo, rel = str(s["id"]).split(":", 2)
        top = next((t for r, t, _ in tops if r == repo and (t / rel).is_file() and not fence.source_hidden(t / rel)), None)
        if top is None:
            continue
        if time.time() > until:
            out[s["id"]] = was.get(s["id"]) or []
            continue
        try:
            lines = (top / rel).read_text(encoding="utf-8", errors="replace").split("\n")
            shown = "\n".join(x for x, fenced in zip(lines, helmlib._common().fenced(lines)) if not fenced)
            out[s["id"]] = day_figures.figures(top, rel, shown, s.get("url"), deadline=0, hides=names)
        except OSError:
            out[s["id"]] = was.get(s["id"]) or []   # a doc that will not open keeps the pictures it had
    day_brief._save(day_brief._root() / day_brief.FIGURES, {"fence": key, "ships": out})


def pictures(console, days):
    """figures.json: {key: image} of the pictures DAYS names, out of the scope's own day folder."""
    with private(console):
        try:
            return day_brief.pictures(days)
        except (AttributeError, TypeError):   # a kept file of another shape: no picture, and the page stands
            return {}


# ── the week, whole ──

def report(days, name, c, reg, got, tasks, judge, ratio, console, ask=None):
    """DAYS filled, with the resources and the kept summary; what the summary's job reads is left in the day folder.
    ASK(day folder, days, fence key): writes a summary now (scope_page), the days then read again with it. The answer is
    the set of sources that did not read here: each costs itself, for the scope's cards and backlog wait on this too.
    A console folder that leads elsewhere is still Refused."""
    import helm_render as hr
    console, bare, now, failed = console or scope_doc.judge(name)[3], copy.deepcopy(days), time.time(), set()
    try:
        split = by_scope(shared_resources(), name, c.scope_marker(name), hr._fence_key(reg, c.confidential_scopes(reg=reg)))   # the key the shared job read it under
        parts = resources(days, got.get("usage"), ratio, split, now, _clock)
    except Exception as e:   # noqa: BLE001  # cq: broad-except numbers of a shape this reader does not know: unread, never none
        failed.add(_failed("resources", e))
        parts = {d["date"]: {k: _unread("it did not read") for k in ("attention", "tokens", "infra")} for d in days}
    try:
        fence = ScopeFence(c, reg, name)
        if fence.torn or fence.blind:
            raise ValueError("the fence does not judge")
        clean = cleaner(fence)
        fill(days, got, tasks, judge, clean)
    except Exception as e:   # noqa: BLE001  # cq: broad-except bare windows that say unread, never a row no fence judged
        _failed("report", e)
        days[:] = bare
        for d in days:
            d.update(prs_unread=True, docs_unread=True, answers_unread=True, groups=None, resources=parts[d["date"]])
        days[-1]["blocked"] = None
        return failed | {"landings", "docs", "answers"}
    raw = copy.deepcopy(days)   # attach() moves rows by the last answer: a second one starts from what was read
    try:
        with private(console) as d:
            day_brief._save(day_brief._resources_file(), {"made": now, "days": {k: dict(v, at=now) for k, v in parts.items()}, "ships": {}})
            key = fence_key(reg, c.confidential_scopes(reg=reg))
            try:
                draw(days, name, c, reg, key)
            except Exception as e:   # noqa: BLE001  # cq: broad-except the pictures drawn before stand
                failed.add(_failed("pictures", e))
            failed |= _attach(days, raw, key, clean)
            day_brief._save(d / KEPT_DAYS, {"fence": key, "days": days})
            if ask:
                ask(d, days, key)
                days[:] = copy.deepcopy(raw)
                failed |= _attach(days, raw, key, clean)
    except OSError as e:
        failed.add(_failed("summary", e))
        days[:] = [dict(d, resources=parts[d["date"]]) for d in raw]
    return failed


def _failed(part, e):
    print("helm: the scope's %s did not read (%s)" % (part, type(e).__name__), file=sys.stderr)   # never e's words: a path may be in them
    return part


def _attach(days, raw, key, clean):
    """day_brief.attach over DAYS, whose rows as read are RAW; the sources that did not read. A kept file of a shape this
    release does not know would stop every later pass too, so it is taken away and its writer makes it again: that file
    alone, for the list of what was blocked on a day that ended is nowhere else."""
    try:
        day_brief.attach(days, key, clean, _clock)
        return set()
    except Exception:   # noqa: BLE001  # cq: broad-except which part failed is asked below, one at a time
        pass
    for name, step in ((day_brief.HELD, lambda d: day_brief.put_blocked(d, key, clean)), (day_brief.FIGURES, lambda d: day_brief.put_figures(d, key, clean)),
                       (day_brief.KEPT, lambda d: day_brief.attach(d, key, clean, _clock))):
        path = day_brief._root() / name
        if not path.exists() or _works(step, raw):
            continue
        aside = path.with_name(name + ".aside")
        path.replace(aside)
        if _works(step, raw):
            aside.unlink()
        else:
            aside.replace(path)   # the fault is not this file's
    days[:] = copy.deepcopy(raw)
    try:
        day_brief.attach(days, key, clean, _clock)
    except Exception as e:   # noqa: BLE001  # cq: broad-except the rows as read stand, with no summary
        _failed("summary", e)
        days[:] = copy.deepcopy(raw)
    return {"summary"}


def _works(step, raw):
    try:
        step(copy.deepcopy(raw))
    except Exception:   # noqa: BLE001  # cq: broad-except the answer is whether it does
        return False
    return True


def cleaner(fence):
    import helm_render as hr
    return lambda v: hr.scrub(hr._scalar(fence.scrub(v)))


def doc_url(slug, branch, row, shown):
    """A doc's file on GitHub; none where the fence rewrote its path, SHOWN. Never its Course page: the pins go by the
    repo's folder name, and another scope's repo may have the same one."""
    ok = slug and shown == row["rel"] and re.match(r"[\w./-]+$", row["rel"])
    return "https://github.com/%s/blob/%s/%s" % (slug, branch, row["rel"]) if ok else None
