"""laptop_report — what a laptop says of its own work that origin lacks, and how another host reads it (tidy-pass D1-A).

No other host holds a key to a laptop, so tidy's pass elsewhere cannot probe one. Each laptop's queue sweep starts
`tidy --self-report --put` instead: the pass's own worktree probe, run there, made into one report,

    {"v": 1, "host": H, "at": <epoch>, "repos": {<repo key>: {"rows": [<row>], "clean": [<branch>], "unread": true}},
     "absent": [<repo key>], "kept_back": {"confidential": N, "guarded": N}, "restack_at": <epoch or null>, "logs_unread": <bool>}

put by `dispatch-queue unpushed put` beside the host rows of refs/regatta/hosts. A row is a branch with something origin
lacks, one rewritten or deleted there, or one in use: {"branch", "wt" (checked out in a worktree), "ahead", "behind", "gone", "upstream",
"dirty" (a count of files), "locked", "owner" (an owner.json under 2 h), "live" (a session on it, as it was read), "kind"}, a false or zero field left out;
"clean" names the worktrees with nothing to say, "absent" the open repos the laptop does not have: one in neither "repos" nor
"absent" was not seen. Never a file's name or text, a path, or a commit message. A confidential
scope's branches and a guarded repo's are in "kept_back" alone, as a count (null: they did not read).

Pure functions, no git and no network of its own: tidy and dispatch-queue both load it. Python 3.9+, stdlib only.
"""
VERSION = 1
FRESH_S = 2 * 86400     # an older report is no evidence of now: the pass says "not verified since" its time
AHEAD_S = 600           # a report stamped later than this past the reader's clock is no report
KINDS = ("dispatched", "ui", "worktree")
COUNTS = ("ahead", "behind", "dirty")
FLAGS = ("wt", "gone", "upstream", "locked", "owner", "live")


def whole(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def compact(row):
    """A report row of one probe row (tidy's REMOTE_PROBE_SH), or None where origin holds all its branch has and nobody is in it."""
    ahead, behind, dirty = (int(row.get(k) or 0) for k in COUNTS)
    gone, upstream = bool(row.get("origin_gone")), bool(row.get("had_upstream"))
    locked, live = bool(row.get("lock2h")), bool(row.get("live"))
    if not (ahead or behind or dirty or locked or live or (gone and upstream)):
        return None
    out = {"branch": row["branch"], "kind": row.get("kind") or "worktree", "wt": True, "ahead": ahead, "behind": behind,
           "dirty": dirty, "gone": gone, "upstream": upstream, "locked": locked,
           "owner": bool(row.get("owner_lock")), "live": live}
    return {k: v for k, v in out.items() if v}


def repo_part(probe_rows, loose):
    """One repo's part: PROBE_ROWS its worktrees' rows, LOOSE {branch: (commits, gone, upstream)} its branches with no worktree. None for
    either is a read that did not finish."""
    if probe_rows is None or loose is None:
        return {"rows": [], "clean": [], "unread": True}
    rows, clean = [], []
    for r in probe_rows:
        c = compact(r)
        rows.append(c) if c else clean.append(r["branch"])
    rows += [{k: v for k, v in (("branch", b), ("ahead", n), ("gone", gone), ("upstream", up)) if v}
             for b, (n, gone, up) in sorted(loose.items())]
    return {"rows": rows, "clean": sorted(clean)}


def unpushed(part):
    """How many of a repo's branches hold work origin lacks (commits, or uncommitted files)."""
    return sum(1 for r in part["rows"] if r.get("dirty") or (r.get("ahead") and not (r.get("gone") and r.get("upstream"))))


def fault(rep, host, now):
    """Why REP is no report of HOST's at NOW, in words for the pass's Not verified, or None."""
    if not isinstance(rep, dict) or rep.get("v") != VERSION:
        return "does not read"
    if str(rep.get("host") or "").lower() != str(host).lower():
        return "names another host"
    if not whole(rep.get("at")) or not isinstance(rep.get("repos"), dict) or not isinstance(rep.get("kept_back"), dict):
        return "does not read"
    if not isinstance(rep.get("absent", []), list) or not all(isinstance(k, str) and k for k in rep.get("absent", [])):
        return "does not read"
    if rep.get("restack_at") is not None and not whole(rep["restack_at"]) or not isinstance(rep.get("logs_unread"), bool):
        return "does not read"
    if any(rep["kept_back"].get(k, "") is not None and not whole(rep["kept_back"].get(k)) for k in ("confidential", "guarded")):
        return "does not read"
    for part in rep["repos"].values():
        if not isinstance(part, dict) or not isinstance(part.get("rows"), list) or not isinstance(part.get("clean"), list) \
                or not all(isinstance(b, str) and b for b in part["clean"]) or not all(row_ok(r) for r in part["rows"]):
            return "does not read"
    if rep["at"] > now + AHEAD_S:
        return "is stamped in the future"
    return None


def row_ok(r):
    return (isinstance(r, dict) and isinstance(r.get("branch"), str) and bool(r["branch"])
            and all(whole(r.get(k, 0)) for k in COUNTS) and all(isinstance(r.get(k, False), bool) for k in FLAGS)
            and r.get("kind", "worktree") in KINDS)


def probe_rows(part, repo):
    """(worktree rows as the probe gives them, [{repo, branch, ahead, gone, upstream}] of the branches with no worktree) of one repo's part."""
    rows, loose = [], []
    for r in part["rows"]:
        if not r.get("wt"):
            loose.append({"repo": repo, "branch": r["branch"], "ahead": r.get("ahead", 0),
                          "gone": r.get("gone", False), "upstream": r.get("upstream", False)})
            continue
        kind = r.get("kind", "worktree")
        rows.append({"repo": repo, "branch": r["branch"], "ahead": r.get("ahead", 0), "behind": r.get("behind", 0),
                     "origin_gone": r.get("gone", False), "had_upstream": r.get("upstream", False), "dirty": r.get("dirty", 0),
                     "lock2h": r.get("locked", False), "owner_lock": r.get("owner", False), "live": r.get("live", False), "kind": kind, "ui_only": kind == "ui"})
    rows += [{"repo": repo, "branch": b, "ahead": 0, "behind": 0, "origin_gone": False, "had_upstream": False, "dirty": 0,
              "lock2h": False, "owner_lock": False, "live": False, "kind": "worktree", "ui_only": False} for b in part["clean"]]
    return rows, loose
