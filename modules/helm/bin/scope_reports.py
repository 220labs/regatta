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
import subprocess
import sys
import time
from pathlib import Path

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
        return all(number(r.get("at")) and all(isinstance(r.get(k), str) for k in ("repo", "branch")) for r in rows)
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
    stamps = []
    with os.scandir(data) as hosts:
        for h in list(hosts):
            if not h.is_dir():
                continue
            try:
                calls = os.scandir(os.path.join(h.path, "calls"))
            except FileNotFoundError:
                continue
            with calls:
                stamps += [os.stat(e.path).st_mtime for e in calls
                           if e.name.endswith(".csv") and first <= e.name[:-4] <= last]
    rows = ur.load_rows({"data": data}, first, last)
    judge = scope_doc.membership(c, reg, name)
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
        out.append({"at": ts, "cost_list": cost})
    # CSVs for today can be partial. Keep their sample age and pending flag, never imply live pricing.
    return {"rows": out, "sampled": max(stamps), "pending": True} if stamps else None


MERGED_MAX = 1000


def merged_since(top, day):
    """Every PR merged since DAY (GitHub's UTC date), by number; None when the search may have been cut. One
    search per repo, never a listing's newest N (a launch past it once unread the whole report) nor one read
    per launch (a busy repo's log holds over a thousand)."""
    r = scope_doc.bounded([os.environ.get("HELM_GH") or "gh", "pr", "list", "--state", "merged", "--search",
                           "merged:>=" + day, "--limit", str(MERGED_MAX), "--json", helmlib.PR_FIELDS],
                          scope_doc.time_left(60), session=False, cwd=str(top))
    if r.returncode:
        raise RuntimeError("gh pr list: exit %d" % r.returncode)
    prs = json.loads(r.stdout or "[]")
    if not isinstance(prs, list) or len(prs) >= MERGED_MAX:
        return None
    return {str(p.get("number")): p for p in prs if isinstance(p, dict) and p.get("number")}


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


def landings(name, c, reg):
    """A scope repo's landings inside the windows, as the shared Reports count them. A `launched` line (and `landed`,
    its spelling before the switch, which every reader takes alike: the core's LAUNCHED_OUTCOMES) dated before the
    windows is skipped before it is judged. On GitHub a numbered line is its PR, counted through one merged search
    per repo dated by mergedAt (with every PR merged in the windows: an attended /finish or a hand merge writes no
    line); a line naming no PR counts at its own time. Off GitHub (`none`, `git`) the line is the merge, counted at
    its own time. A PR counts once wherever it is cloned (its url). No shared PR cache or raw log text."""
    judge = scope_doc.membership(c, reg, name)
    import helm_render as hr
    # A day before the first window: GitHub dates a search in UTC, the windows run in the board's zone.
    since = (dt.date.fromisoformat(hr.reports_view([], time.time(), empty=True)[0]["date"])
             - dt.timedelta(days=1)).isoformat()
    since_ts = dt.datetime.fromisoformat(since).replace(tzinfo=dt.timezone.utc).timestamp()
    rows, counted = [], set()

    for repo, top in scope_tops(name, c, reg):
        if judge({"_cwd": str(top)}) != "mine":
            continue
        gd = scope_doc._git_common(top)
        if gd is None:
            raise ValueError("unread landing records")
        try:
            log = (gd / "claude" / c.AUTOFINISHED).read_text(encoding="utf-8")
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
            rows.append({"at": at, "repo": repo, "branch": parts[2]})
        for n, pr in prs.items():
            branch = pr.get("headRefName")
            key = pr.get("url") if isinstance(pr.get("url"), str) and pr.get("url") else (repo, "#" + n)
            if not isinstance(branch, str) or key in counted:
                continue
            at = helmlib._iso_ts(pr.get("mergedAt"))
            if not number(at):
                raise ValueError("unread landing time")
            counted.add(key)
            rows.append({"at": at, "repo": repo, "branch": branch})
    return {"rows": rows}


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


READERS = ("landings", "usage", "weekly", "backlog")


def start(ex, name):
    """The four readers, submitted to EX at once: build() starts them before the shared pass, so its time never
    starves them. {kind: future}."""
    return {kind: ex.submit(read, name, kind) for kind in READERS}


def attach(state, name, c, reg, sc, tasks, ratio, early=None):
    """Reports and backlog attached only to the private scope document. Tasks retain source folders. EARLY: the
    readers' futures start() made; without them they run here, at once."""
    import helm_render as hr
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

    # The four readers are independent children: at once, so their bounds overlap rather than add up.
    if early is not None:
        got = {kind: f.result() for kind, f in early.items()}
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as ex:
            got = {kind: f.result() for kind, f in start(ex, name).items()}
    for t in tasks:
        d = day_of(t.get("built_at") or t.get("updated"))
        # A skipper record's runs are loose spend, never finished steps, as the shared Reports judge them.
        if d is not None and not t.get("skipper_record") and judge(t) == "mine" and t.get("status") in helmlib.BUILT:
            d["finished"].append({"title": t.get("title"), "task": t.get("id"), "repo": t.get("repo")})
    sources = {}
    landed = got["landings"]
    sources["landings"] = {"state": "ok" if landed is not None else "unread"}
    for row in (landed or {}).get("rows") or []:
        d = day_of(row.get("at"))
        if d is not None:
            d["landed"].append({k: row[k] for k in ("repo", "branch")})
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
    passes = got["weekly"]
    sources["weekly"] = {"state": "ok" if passes is not None and all(r.get("word") != "unread" for r in passes.get("rows", [])) else "unread"}
    weekly_rows = (passes or {}).get("rows") or []
    for row in weekly_rows:
        row["cost_eff"] = round(row["cost_list"] * ratio, 4) if number(row.get("cost_list")) and number(ratio) else None
    state["days"] = days
    state["reports"] = {"done": days[-1]["finished"], "spend_list": days[-1]["spend_list"],
                        "spend_eff": days[-1]["spend_eff"], "spend_pending": True,
                        "landed_week": sum(len(d["landed"]) for d in days) if landed is not None else None,
                        "weekly": weekly_rows, "sources": sources}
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
    try:
        c, reg, sc, _ = scope_doc.judge(name)
        anchor = Path(sc["repos"][0])
        if not anchor.is_absolute():
            anchor = c.PROJECTS / anchor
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
