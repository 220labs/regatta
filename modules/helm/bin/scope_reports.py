"""Private report readers for scope_doc. Each runs in a bounded child inside the scope.

`numbers --scope` only unmasks a pass name; its totals still span every scope. Read usage rows
instead, judging their folders with scope_doc's membership rule before adding any dollars.
No scoped result is cached in the shared board's folder.
"""
import datetime as dt
import hashlib
import json
import math
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

import gh_prs
import helmlib
import scope_doc

HERE = Path(__file__).resolve().parent


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


def shape(doc, kind):
    if not isinstance(doc, dict):
        return False
    if kind == "backlog":
        return (isinstance(doc.get("items"), list) and all(isinstance(i, dict) for i in doc["items"])
                and isinstance(doc.get("projects", []), list) and all(isinstance(p, dict) for p in doc.get("projects", []))
                and isinstance(doc.get("sources"), dict) and isinstance(doc.get("counts"), dict))
    rows = doc.get("rows")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return False
    if kind == "usage":
        return number(doc.get("sampled")) and all(number(r.get("at")) and number(r.get("cost_list")) for r in rows)
    if kind == "landings":
        halts = doc.get("stopped", [])
        return isinstance(halts, list) and all(isinstance(r, dict) and number(r.get("at")) and all(isinstance(r.get(k), str) for k in ("repo", "branch"))
                                               for r in rows + halts) and all(isinstance(r.get("why"), str) for r in halts) \
            and isinstance(doc.get("others"), list) and all(number(at) for at in doc["others"]) \
            and (doc.get("sent") is None or isinstance(doc["sent"], list) and all(isinstance(r, dict) and number(r.get("at")) and isinstance(r.get("repo"), str) for r in doc["sent"]))
    if kind == "docs":
        return all(all(isinstance(r.get(k), str) for k in ("sid", "name", "repo", "rel", "slug")) and isinstance(r.get("steps"), list) for r in rows)
    if kind == "answers":
        return all(number(r.get("at")) and all(isinstance(r.get(k), str) for k in ("who", "repo", "rel", "item", "title", "pick", "text")) for r in rows)
    return all(all(isinstance(r.get(k), str) for k in ("what", "day", "word", "note")) for r in rows)


def read(name, kind):
    """A failed peer is unread, independently of the other readers. No stderr crosses the boundary."""
    if kind == "backlog" and os.environ.get("PLAN_NO_BACKLOG"):
        return None
    cmd = [sys.executable, str(HERE / "scope_reports.py"), kind, name]
    if kind == "backlog":
        cmd = [sys.executable, str(HERE.parent / "libexec" / "helm"), "backlog", "--json", "--scope", name]
    try:
        p = scope_doc.bounded(cmd, scope_doc.time_left(60))
        doc = json.loads(p.stdout) if p.returncode == 0 else None
        return doc if shape(doc, kind) else None
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
        return None


TOKENS = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")


def _raw_hosts(ur):
    """The hosts whose usage files this one fetches as they are (usage-report's `pull`). What a host pushes here, or a
    node exports, comes without a confidential scope's rows; where the settings do not read, any other host's may."""
    try:
        pull = ur.load_config().get("pull") or []
    except (Exception, SystemExit):   # noqa: BLE001  # cq: broad-except settings that do not read promise nothing whole
        return set()
    out = set()
    for e in pull if isinstance(pull, list) else ():
        src = e.get("source") if isinstance(e, dict) else e
        parts = [x for x in str(src or "").rpartition(":")[2].split("/") if x]
        if parts and not (isinstance(e, dict) and e.get("records_only")) and parts[-2:-1] != [ur.EXPORT_DIR]:
            out.add(parts[-1].casefold())
    return out


def _read_to(ur, data, here, days):
    """Up to when every host that still collects has its calls here, as helm_render.usage_spend judges the days: never by
    a file's time, which a later rewrite or a copy moves. A host collects a day once it ends, at its first tick past
    midnight, so its newest file's day is whole up to that midnight; one that collects hourly says when it last did. A
    host whose newest day is before yesterday stopped, and holds nothing back; this one always counts. 0: this host
    collected nothing, so its own calls are in no file."""
    import helm_render as hr
    ends, own, live = [], False, (dt.date.fromisoformat(days[-1]["date"]) - dt.timedelta(days=1)).isoformat()
    for h in Path(data).iterdir():
        newest, mine = max(ur.day_stems(h), default=""), h.name.casefold() == here
        if not newest or not (mine or newest >= live):
            continue
        own = own or mine
        try:
            at = helmlib._iso_ts(json.loads((h / ".collected-hour").read_text(encoding="utf-8")).get("at"))
        except FileNotFoundError:
            at = dt.datetime.combine(dt.date.fromisoformat(newest), dt.time(), tzinfo=hr._tz_info()).timestamp()
        if not number(at):
            raise ValueError("unread collect time")
        ends.append(at)
    return min(ends) if own else 0


def usage(name, c, reg):
    import backlog
    ur = backlog.load_peer("usage-report")
    if ur is None:
        return None
    import helm_render as hr
    days = hr.reports_view([], time.time(), empty=True)
    first = days[0]["date"]
    last = (dt.date.fromisoformat(days[-1]["date"]) + dt.timedelta(days=1)).isoformat()
    data = ur.data_dir()
    # glob's empty answer is not proof that a missing or unread folder collected no spend: list each host's
    # calls/ folder ourselves (glob swallows an unlistable one), so any listing failure leaves spend unread.
    stamps, held = [], set()
    with os.scandir(data) as hosts:
        for h in list(hosts):
            if not h.is_dir():
                continue
            try:
                calls = os.scandir(os.path.join(h.path, "calls"))
            except FileNotFoundError:
                continue
            with calls:
                own = [os.stat(e.path).st_mtime for e in calls
                       if e.name.endswith(".csv") and first <= e.name[:-4] <= last]
            stamps += own
            held |= {h.name.casefold()} if own else set()
    rows = ur.load_rows({"data": data}, first, last)
    judge = scope_doc.membership(c, reg, name)
    tops = {}
    for repo, top in scope_tops(name, c, reg):
        tops.setdefault(repo, []).append(top)
    verdicts = {}   # rows repeat a few dozen folders; each judgement costs git calls
    out, seen = [], set()
    for r in rows:
        path = ur.project_path(r.get("project"))
        if path and path not in verdicts:
            verdicts[path] = judge({"_cwd": path})
        if not path or verdicts[path] != "mine":
            continue
        # Exported/blanked rows have lost their identity and cannot supply this scope's spend.
        cost = r.get("cost")
        if not number(cost):
            raise ValueError("invalid spend")
        ts = helmlib._iso_ts(r.get("last") or r.get("first"))
        if ts is None:
            raise ValueError("invalid spend time")
        key = tuple(str(r.get(k) or "") for k in ("host", "day", "session", "model", "effort", "skill", "agent", "entry", "branch", "project"))
        if key in seen:
            continue
        seen.add(key)
        out.append({"at": ts, "cost_list": cost, "repo": hr._checkout_of(path, tops) or hr.repo_name(path) or Path(path).name,
                    "branch": str(r.get("branch") or ""), "session": str(r.get("session") or ""),
                    "tokens": sum(int(float(r.get(k) or 0)) for k in TOKENS)})
    # CSVs for today can be partial. Keep their sample age and pending flag, never imply live pricing. Past READ_TO, and
    # wherever another host's files are FENCED (this scope's rows left out of them), a day's figure is a floor (scope_days).
    if not stamps:
        return None
    here = str(ur.this_host() or "").casefold()
    return {"rows": out, "sampled": max(stamps), "read_to": _read_to(ur, data, here, days), "fenced": bool(held - {here} - _raw_hosts(ur)), "pending": True}


MERGED_MAX = 1000


def merged_since(top, day):
    """Every PR merged since DAY (GitHub's UTC date), by number; None when the search may have been cut. One
    search per repo, never a listing's newest N (a launch past it once unread the whole report) nor one read
    per launch (a busy repo's log holds over a thousand)."""
    prs = _pr_list(top, helmlib.PR_FIELDS, "merged", MERGED_MAX, "merged:>=" + day)
    if len(prs) >= MERGED_MAX:
        return None
    return {str(p.get("number")): p for p in prs if p.get("number")}


def _pr_list(top, fields, state, limit, search=None, cap=60):
    """TOP's own origin's pull requests, by its name on GitHub: in a fork's clone gh reads the parent's (gh_prs). Never
    those opened on the parent (gh_prs.own): another scope's fork of it would show its own there."""
    return gh_prs.listed(gh_prs.origin_slug(top), fields, state, limit, top=top, search=search, timeout=scope_doc.time_left(cap))


SENT_AT_ONCE = 6
SENT_S, LANDINGS_S = 20, 45   # the open lists' seconds, all repos', and how far into its own 60 the landings reader may still ask for them


def sent_since(top, day, cap):
    """TOP's pull requests opened since DAY and still open, offered to be merged; None when the listing may have been cut.
    CAP: the seconds it may take."""
    prs = _pr_list(top, helmlib.PR_FIELDS, "open", MERGED_MAX, "created:>=" + day, cap)
    return None if len(prs) >= MERGED_MAX else [p for p in prs if gh_prs.waits(p)]


def open_urls(top):
    """{branch: url} of TOP's open pull requests, where a landing that stopped still waits; {} when GitHub does not say."""
    try:
        return {str(p.get("headRefName")): p.get("url") for p in _pr_list(top, "headRefName,url", "open", 200)}
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        return {}


def forge_of(c, top):
    """TOP's forge as the core reads it (forge_read: an ssh alias resolved, the registry's word, `unreadable` read as
    `github`, the strictest); HELM_GH, the suites' stand-in, answers `github` for any origin."""
    if os.environ.get("HELM_GH"):
        return "github"
    return c.forge_read(str(top))[0]


def registry_tops(c, reg):
    """{repo: [checkout]} for each registry repo cloned here, from REG, the registry main() read once (cloned_repos'
    rule: PROJECTS/<key> holding .git). A second read could tear and answer [], a false zero."""
    out = {}
    for key in (reg or {}).get("repos") or {}:
        top = c.PROJECTS / key
        if isinstance(key, str) and (top / ".git").exists():
            out.setdefault(top.name, []).append(top)
    return out


def scope_tops(name, c, reg):
    """(repo, top) for each registry repo cloned here, and each absolute folder the scope's own entries name
    (scope_doc takes such an anchor; repo_tops knows registry keys alone), one per real path."""
    out, real = [], set()
    tops = [(repo, Path(t)) for repo, ts in registry_tops(c, reg).items() for t in ts]
    sc = ((reg or {}).get("scopes") or {}).get(name) or {}
    for e in sc.get("repos") or []:
        if isinstance(e, str) and e.startswith("/") and not c.is_glob(e) and Path(e).is_dir():
            # a checkout's own top only: a plain folder (no landings of its own) never unreads the scope's
            if not os.path.lexists(os.path.join(e, ".git")):
                continue
            own = c.git_checkout(e)
            if not own:
                raise ValueError("unread landing records")   # a checkout git could not read is unread, never left out
            if os.path.realpath(own) == os.path.realpath(e):
                tops.append((Path(e).name, Path(e)))
    for repo, top in tops:
        rp = os.path.realpath(top)
        if rp not in real:
            real.add(rp)
            out.append((repo, top))
    return out


def own_tops(name, c, reg, left=None):
    """[(repo, top, its git dir)] of the checkouts that are this scope's alone. One whose git dir is a link into another
    scope's repo, or cannot be read, leaves the reader unread, never short. One that only shares its folder's name with
    another scope's repo is `split` to membership, so it is in neither report, as in no card and no spend of theirs. LEFT:
    a list that gets each such checkout, for the page to say how many."""
    judge, out = scope_doc.membership(c, reg, name), []
    for repo, top in scope_tops(name, c, reg):
        if judge({"_cwd": str(top)}) != "mine":
            try:
                key = str(top.relative_to(c.PROJECTS))
            except ValueError:
                continue
            takers = {n for n, sc in c.confidential_scopes(reg=reg).items() if c.scope_of_repo(key, reg={"scopes": {n: sc}})[0]}
            if takers == {name}:   # ours alone by its key: either its name is another's too, or git reads another repo there
                gd = scope_doc._git_common(top)
                real = Path(os.path.realpath(gd)) if gd is not None else None
                if real != Path(os.path.realpath(c.PROJECTS)) / key / ".git":
                    raise ValueError("unread checkout")
                if left is not None:
                    left.append(top)
            continue
        gd = scope_doc._git_common(top)
        real = Path(os.path.realpath(gd)) if gd is not None else None
        if real is None or judge({"_cwd": str(real.parent if real.name == ".git" else real)}) != "mine":
            raise ValueError("unread checkout")
        out.append((repo, top, gd))
    return out


def landings(name, c, reg):
    """A scope repo's landings inside the windows, as the shared Reports count them. A `launched` line (and `landed`,
    its spelling before the switch, which every reader takes alike: the core's LAUNCHED_OUTCOMES) dated before the
    windows is skipped before it is judged. On GitHub a numbered line is its PR, counted through one merged search
    per repo dated by mergedAt (with every PR merged in the windows: an attended /finish or a hand merge writes no
    line); a line naming no PR counts at its own time. Off GitHub (`none`, `git`) the line is the merge, counted at
    its own time. A PR counts once wherever it is cloned (its url). No shared PR cache. `stopped`: the landings that
    stopped and have not landed since. Titles and the log's words go through the scope's own fence. Of a repo shared with a
    team only the fleet's own pull requests are rows (gh_prs.ours): `others`, when each of the rest merged, is for a count
    alone. `sent`: ours opened in the windows and still waiting for a merge, None where a repo's did not read."""
    import day_ships
    import helm_render as hr
    import scope_days
    # A day before the first window: GitHub dates a search in UTC, the windows run in the board's zone.
    since = (dt.date.fromisoformat(hr.reports_view([], time.time(), empty=True)[0]["date"])
             - dt.timedelta(days=1)).isoformat()
    since_ts = dt.datetime.fromisoformat(since).replace(tzinfo=dt.timezone.utc).timestamp()
    rows, stopped, counted, words, left = [], [], set(), scope_days.ScopeFence(c, reg, name).scrub, []
    logins, others, asked, t0 = gh_prs.accounts(reg), [], [], time.monotonic()

    for repo, top, gd in own_tops(name, c, reg, left):
        f = gd / "claude" / c.AUTOFINISHED
        if f.is_symlink() or f.parent.is_symlink():
            raise ValueError("linked landing records")
        try:
            log = f.read_text(encoding="utf-8")
        except FileNotFoundError:
            log = ""   # no landing log yet is ordinary; an unreadable one is not empty
        github = forge_of(c, top) == "github"
        if github and os.environ.get("PLAN_NO_GH"):
            return None   # a PR's merge is GitHub's to tell
        prs = merged_since(top, since) if github else {}
        if prs is None:
            return None
        for line in log.splitlines():
            parts = line.split(" ", 3)
            if len(parts) < 3 or parts[1] not in c.LAUNCHED_OUTCOMES:
                continue
            at = helmlib._iso_ts(parts[0])
            if not number(at) or at < since_ts:
                continue   # undatable or before the windows: the shared Reports skip it too
            m = re.search(r"#(\d+)\b", parts[3] if len(parts) == 4 else "")
            if github and m:
                continue   # its PR, counted below when it merged in the windows
            key = (repo, "#" + m.group(1)) if m else (repo, parts[2], at)
            if key in counted:
                continue
            counted.add(key)
            rows.append({"at": at, "repo": repo, "branch": parts[2], "outcome": parts[1], "number": m.group(1) if m else None,
                         "detail": words(parts[3]) if len(parts) == 4 else ""})
        for n, pr in prs.items():
            branch = pr.get("headRefName")
            key = pr.get("url") if isinstance(pr.get("url"), str) and pr.get("url") else (repo, "#" + n)
            if not isinstance(branch, str) or key in counted:
                continue
            at = helmlib._iso_ts(pr.get("mergedAt"))
            if not number(at):
                raise ValueError("unread landing time")
            counted.add(key)
            if not gh_prs.ours(pr, logins):
                others.append(at)
                continue
            rows.append({"at": at, "repo": repo, "branch": branch, "title": words(str(pr.get("title") or "")), "number": n,
                         "url": pr.get("url") if isinstance(pr.get("url"), str) else None})
        asked += [(repo, top)] if github else []
        landed = {pr.get("headRefName") for pr in prs.values()}
        halts = {b: x for b, x in day_ships.halted(c.autofinished(gd)).items() if x[0] >= since_ts and b not in landed}
        where = open_urls(top) if halts and github else {}
        stopped += [{"at": at, "repo": repo, "branch": b, "why": words(why), "url": where.get(b)} for b, (at, why) in halts.items()]
    sent = _sent(asked, since, logins, counted, words, min(time.monotonic() + SENT_S, t0 + LANDINGS_S))
    return {"rows": rows, "stopped": stopped, "left_out": len(left), "others": others, "sent": sent}


def _sent(asked, since, logins, counted, words, until):
    """Ours, opened since SINCE and still waiting for a merge, in the repos ASKED [(name, checkout)]; None where one did not
    read by UNTIL. Asked last and in seconds of its own: this reader's parent ends it at 60, and the landings must stand.
    SENT_AT_ONCE at a time: a scope of 20 repos asked in turn would run out of them at every pass."""
    from concurrent.futures import ThreadPoolExecutor

    def one(top):
        try:
            left = until - time.monotonic()
            return sent_since(top, since, left) if left > 0 else None
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
            return None
    sent = []
    with ThreadPoolExecutor(max_workers=SENT_AT_ONCE) as pool:
        read = list(pool.map(one, [top for _repo, top in asked]))
    for (repo, _top), mine in zip(asked, read):
        if mine is None:
            return None
        for pr in mine:
            at, key = helmlib._iso_ts(pr.get("createdAt")), pr.get("url") or (repo, pr.get("number"))
            if number(at) and key not in counted and gh_prs.ours(pr, logins):
                counted.add(key)
                sent.append({"at": at, "repo": repo, "number": str(pr.get("number")), "title": words(str(pr.get("title") or "")),
                             "url": pr.get("url") if isinstance(pr.get("url"), str) else None})
    return sent


def _doc_reader(name, c, reg, left=None):
    """(the checkouts as helm_render's doc readers take them, their fence, {repo name: (GitHub slug, branch, the docs
    there)})."""
    import helm_render as hr
    import scope_days
    tops, web = {}, {}
    for repo, top, _gd in own_tops(name, c, reg, left):
        tops.setdefault(repo, []).append(top)
        slug, branch = gh_prs.origin_slug(top), hr._checkout_branch(top)
        if repo in web and web[repo][0] != slug:   # two repos of one name: a row does not say which, so none is linked
            slug = None
        web[repo] = (slug, branch, _published(top, branch) if slug else set())
    fence = scope_days.ScopeFence(c, reg, name, [t for ts in tops.values() for t in ts])
    return tops, fence, web


def _published(top, branch):
    """The docs GitHub holds on BRANCH, as TOP's copy of origin has it (its own BRANCH where it never fetched one); none
    where git does not say. By the ref's commit: a branch is named for its topic, and a command line is read by every login."""
    how = dict(stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=scope_doc.time_left(20))
    try:
        r = subprocess.run(["git", "-C", str(top), "for-each-ref", "--format=%(objectname) %(refname)", "refs/remotes/origin", "refs/heads"], **how)
        refs = dict(x.split(" ", 1)[::-1] for x in r.stdout.splitlines())
        sha = refs.get("refs/remotes/origin/" + branch) or refs.get("refs/heads/" + branch)
        return set(subprocess.run(["git", "-C", str(top), "ls-tree", "-rz", "--name-only", sha, "--", "docs/"], **how).stdout.split("\0")) if sha else set()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return set()   # cq: silent-handler a row without its link is a row


def _url(web, rel, shown):
    """The page of the doc REL, named SHOWN on the page; none for one only its own branch holds yet: no link, never a 404."""
    import scope_days
    slug, branch, there = web
    return scope_days.doc_url(slug, branch, {"rel": rel}, shown) if rel in there else None


def _docs_read(tops, fence, since):
    """Raises where a docs folder will not list or a doc changed since SINCE will not read: doc_records passes over both.
    A checkout with no docs/ has none; a link out of the scope is not looked behind."""
    def listed(folder):
        if fence.source_hidden(folder):
            return []
        with os.scandir(str(folder)) as it:
            return list(it)
    for top in (t for ts in tops.values() for t in ts):
        if not os.path.lexists(str(top / "docs")):
            continue
        held = listed(top / "docs")
        for e in held + [x for d in held if d.is_dir() for x in listed(d.path)]:
            if not e.name.endswith(".md") or fence.source_hidden(e.path) or e.is_symlink() and not os.path.exists(e.path):
                continue
            st = e.stat()
            if stat.S_ISREG(st.st_mode) and st.st_mtime >= since:
                with open(e.path, "rb") as fh:
                    fh.read(1)


def docs(name, c, reg):
    """The scope's Course docs changed this week, as day_ships.doc_record reads them, each with its page on GitHub."""
    import helm_render as hr
    left = []
    tops, fence, web = _doc_reader(name, c, reg, left)
    since = hr.reports_view([], time.time(), empty=True)[0]["starts"]
    _docs_read(tops, fence, since)
    rows = hr.doc_records(since, fence, tops=tops)
    k = hr._keel()
    if fence.torn or fence.blind or k is None or not hasattr(k, "keel_parse"):
        return None
    for r in rows:
        r["url"] = _url(web[r["repo"]], r["rel"], fence.scrub(r["rel"]))
    return {"rows": rows, "left_out": len(left)}


def answers(name, c, reg):
    """The answers written into the scope's docs this week, read from its checkouts' own history (git_answers); None where
    git would not tell a part of it."""
    import helm_render as hr
    tops, fence, web = _doc_reader(name, c, reg)
    unsure = []
    got = hr.git_answers(hr.reports_view([], time.time(), empty=True)[0]["starts"], fence, tops=tops, unsure=unsure)
    k = hr._keel()
    if unsure or fence.torn or fence.blind or k is None or not hasattr(k, "parse"):
        return None
    out = []
    for at, who, repo, rel, item, title, pick, text in got:
        shown = fence.scrub(rel)
        out.append({"at": at, "who": who, "repo": repo, "rel": shown, "item": str(item), "title": title, "pick": str(pick or ""), "text": text,
                    "url": _url(web[repo], rel, shown)})
    return {"rows": out}


def local_file(path, anchor):
    """A receipt never follows an anchor's linked folder into another scope."""
    for p in (path, *path.parents):
        if p == anchor:
            break
        if p.is_symlink():
            raise ValueError("linked weekly record")
    return path.exists()


def recorded(sp, info, day, rel):
    """The pass removes its untracked copies after committing them. Use its existing ref reader too."""
    p = info["anchor"] / rel
    if local_file(p, info["anchor"]):
        return p.read_text(encoding="utf-8")
    return sp.committed(info, day, rel)


def vault_missing(sp):
    """Whether weekly-run says plainly that this host has no vault (`vault MISSING`), the one case a complete
    Dream reads `unverified`; a failed or silent `where` is unread (scope-pass's where_vault reads both as None)."""
    try:
        r = subprocess.run([str(Path(sp.__file__).resolve().parent / "weekly-run"), "where"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, errors="replace", timeout=15)
    except (OSError, subprocess.SubprocessError, AttributeError, TypeError):
        return False
    return any(line.strip() == "vault MISSING" for line in r.stdout.splitlines())


def dream_word(sp, name, day, raw):
    """A historical pass certifies its committed export, even after the singleton inbox moves on. RAW: the receipt
    weekly() read (its working copy, else the committed one). A host with no vault cannot see the export: a
    complete receipt reads `unverified` there, which leaves the weekly source readable."""
    info, _ = sp.resolve(name, day)
    rc = json.loads(raw or "{}")
    if rc.get("scope") != sp.label(info) or rc.get("day") != day:
        return "unread"
    word = rc.get("receipt")
    if word in ("held", "failed"):
        return word
    if word != "complete":
        return "unread"
    if not info.get("vault"):
        return "unverified" if vault_missing(sp) else "unread"
    rel = "inbox/upstream/" + name + ".md"
    log = subprocess.run(["git", "-C", str(info["vault"]), "log", "--format=%H", "main", "--", rel],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
    if log.returncode:
        return "unread"
    for sha in log.stdout.split():
        blob = subprocess.run(["git", "-C", str(info["vault"]), "cat-file", "blob", sha + ":" + rel],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
        if blob.returncode == 0 and hashlib.sha256(blob.stdout).hexdigest() == rc.get("sha256") \
                and sp.heading_ok(blob.stdout.decode("utf-8", "replace"), info, day, safe=True):
            return "complete"
    return "unread"


def weekly(name, c, anchor):
    """Dream's verified export receipt and Evolve's recorded verdicts; never read the global log."""
    import backlog
    evolve = backlog.load_peer("evolve")
    sp_reader = backlog.load_peer("scope-pass")
    sp = helmlib.peer("scope-pass")
    if evolve is None or sp_reader is None or sp is None:
        return None
    rows = []
    label = c.scope_marker(name)
    import helm_render as hr
    # the board's own seven days (its zone and its 07:00 boundary), newest last, as the windows are drawn
    pass_days = [d["date"] for d in hr.reports_view([], time.time(), empty=True)][::-1]
    wf = anchor / ".claude/workflow.json"
    main = json.loads(wf.read_text(encoding="utf-8")).get("main") if local_file(wf, anchor) else None
    info = {"anchor": anchor, "main": main or "main"}
    for day in pass_days:
        # Evolve's state receipt is authoritative for quiet/not_due; the anchor also keeps completes.
        p = evolve.state_dir() / "receipts" / label.replace(":", "-") / (day + "-receipt.json")
        raw = p.read_text(encoding="utf-8") if local_file(p, evolve.state_dir()) else \
            recorded(sp_reader, info, day, "evolve/" + day + "-receipt.json")
        if raw is not None:
            rc = json.loads(raw)
            word = rc.get("receipt")
            if rc.get("scope") != label or rc.get("day") != day or word not in ("complete", "quiet", "not_due", "held", "failed"):
                raise ValueError("invalid weekly receipt")
            rows.append({"what": "Evolve", "day": day, "word": word, "note": "Recorded pass verdict",
                         "cost_list": rc.get("cost_usd") if number(rc.get("cost_usd")) else None})
        dream = recorded(sp_reader, info, day, "dreams/" + day + "-receipt.json")
        held = recorded(sp_reader, info, day, "dreams/" + day + "-receipt-held.json")
        if dream is None and held is None:
            continue
        for raw in (dream, held):
            if raw is not None:
                rc = json.loads(raw)
                if rc.get("scope") != label or rc.get("day") != day:
                    raise ValueError("invalid dream receipt")
        word = dream_word(sp_reader, name, day, dream or held)
        rows.append({"what": "Dream", "day": day, "word": word,
                     "note": {"complete": "Export receipt verified",
                              "unverified": "Export receipt unverified here (no vault on this host)"}.get(
                                  word, "Export receipt " + word)})
    return {"rows": rows}


DAY_READERS = ("landings", "usage", "docs", "answers")   # what the daily report alone needs (scope_page)
READERS = DAY_READERS + ("weekly", "backlog")


def start(ex, name, kinds=READERS):
    """The readers, submitted to EX at once: build() starts them before the shared pass, so its time never
    starves them. {kind: future}."""
    return {kind: ex.submit(read, name, kind) for kind in kinds}


def attach(state, name, c, reg, sc, tasks, ratio, early=None, console=None, ask=None):
    """Reports and backlog attached only to the private scope document. Tasks retain source folders. EARLY: the
    readers' futures start() made; without them they run here, at once. CONSOLE: the scope's console folder, where the
    day's kept words live (judge()'s, read again without it); ASK: scope_days.report's."""
    import helm_render as hr
    import scope_days
    judge = scope_doc.membership(c, reg, name)
    days = hr.reports_view([], state["as_of"], empty=True)
    tz = hr._tz_info()

    def day_of(ts):
        if not number(ts):
            return None
        try:
            stamp = dt.datetime.fromtimestamp(ts, tz) - dt.timedelta(hours=7)
        except (ValueError, OverflowError, OSError):   # a millisecond stamp: out of the calendar's range
            return None
        return next((d for d in days if d["date"] == stamp.date().isoformat()), None)

    # The readers are independent children: at once, so their bounds overlap rather than add up.
    if early is not None:
        got = dict(dict.fromkeys(READERS), **{kind: f.result() for kind, f in early.items()})
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(READERS)) as ex:
            got = {kind: f.result() for kind, f in start(ex, name).items()}
    sources = {}
    for kind in ("landings", "docs", "answers"):
        sources[kind] = {"state": "ok" if got[kind] is not None else "unread"}
    spent = got["usage"]
    sources["spend"] = {"state": "ok" if spent is not None else "unread", "sampled": (spent or {}).get("sampled")}
    for d in days:
        d.update(spend_list=0.0 if spent is not None else None, spend_eff=None, spend_pending=True)
    for r in (spent or {}).get("rows") or []:
        d = day_of(r.get("at"))
        if d is not None and number(r.get("cost_list")):
            d["spend_list"] = round(d["spend_list"] + r["cost_list"], 4)
    for d in days:
        d["spend_eff"] = round(d["spend_list"] * ratio, 4) if number(d["spend_list"]) and number(ratio) else None
    failed = scope_days.report(days, name, c, reg, got, tasks, judge, ratio, console, ask) or ()
    sources.update({kind: {"state": "unread"} for kind in failed})
    passes = got["weekly"]
    sources["weekly"] = {"state": "ok" if passes is not None and all(r.get("word") != "unread" for r in passes.get("rows", [])) else "unread"}
    weekly_rows = (passes or {}).get("rows") or []
    for row in weekly_rows:
        row["cost_eff"] = round(row["cost_list"] * ratio, 4) if number(row.get("cost_list")) and number(ratio) else None
    state["days"] = days
    state["reports"] = {"done": days[-1]["finished"], "spend_list": days[-1]["spend_list"],
                        "spend_eff": days[-1]["spend_eff"], "spend_pending": days[-1]["spend_pending"],
                        "landed_week": sum(len(d["landed"]) for d in days) if sources["landings"]["state"] == "ok" else None,
                        "weekly": weekly_rows, "sources": sources}
    left = [n for n in ((got[k] or {}).get("left_out") for k in ("landings", "docs")) if number(n)]   # either reader tells it; none read: not known
    if left:
        state["reports"]["left_out"] = max(left)
    doc = got["backlog"]
    if doc is None:
        doc = hr.backlog_empty("the scope's backlog reader is unread")
        doc["sources"] = {"backlog": "the scope's backlog reader is unread"}   # never read as a registry failure
    # Rejudge identities with the document's wider overlap rule (relative and peer keys included).
    items = [i for i in doc.get("items", []) if judge({"repo": i.get("project")}) == "mine"]
    doc["items"] = items
    doc["projects"] = [p for p in doc.get("projects", []) if judge({"repo": p.get("name")}) == "mine"]
    doc["counts"] = {k: sum(i.get("group") == k for i in items) for k in doc.get("counts", {})}
    doc["counts_real"], doc["items_real"] = dict(doc["counts"]), len(items)
    # These are the shared starter's fleet budgets and Course page, not this scope's work.
    doc["budgets"] = {}
    doc["course"] = {"url": None, "state": "read-only scope document"}
    return doc


def main():
    kind, name = sys.argv[1:]
    import scope_days
    try:
        c, reg, sc, console = scope_doc.judge(name)
        anchor = Path(sc["repos"][0])
        if not anchor.is_absolute():
            anchor = c.PROJECTS / anchor
        if kind in ("docs", "answers"):
            with scope_days.private(console):   # their caches hold the scope's words: never the shared folder
                doc = {"docs": docs, "answers": answers}[kind](name, c, reg)
            print(json.dumps(doc, allow_nan=False))
            return 0 if doc is not None else 1
        readers = {"usage": lambda: usage(name, c, reg), "landings": lambda: landings(name, c, reg),
                   "weekly": lambda: weekly(name, c, anchor)}
        doc = readers[kind]()
        if doc is None:
            return 1
        print(json.dumps(doc, allow_nan=False))
    except (scope_doc.Refused, OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError, ImportError,
            subprocess.TimeoutExpired, SystemExit):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
