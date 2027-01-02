"""One `gh pr list` for helm's readers: a repo's pull requests as its own origin names it (helmlib.repo_prs, the daily
report's words). Python 3.9, stdlib only."""
import json
import os
import re
import subprocess


def origin_slug(top, remote="origin"):
    """`owner/name` of the GitHub repo TOP's origin (or another REMOTE) names, as its config spells it; None for another
    host or an alias."""
    try:
        url = subprocess.run(["git", "-C", str(top), "config", "--get", "remote.%s.url" % remote], capture_output=True, text=True,
                             timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"(?:^|[/@.])github\.com[:/]+([\w.-]+/[\w.-]+?)(?:\.git)?/?\s*$", url)
    return m.group(1) if m else None


def listed(slug, fields, state, limit, top=None, search=None, timeout=60):
    """`gh pr list`'s rows, raising where gh does not answer. SLUG names the repo: in a fork's clone gh reads the parent's
    pull requests, and the fork's own landings never show. None: the repo TOP's folder resolves to."""
    r = subprocess.run([os.environ.get("HELM_GH") or "gh", "pr", "list", *(["--repo", slug] if slug else []), "--state", state,
                        *(["--search", search] if search else []), "--limit", str(limit), "--json", fields],
                       cwd=str(top) if top else None, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError((r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1][:160])
    rows = json.loads(r.stdout or "[]")
    if not isinstance(rows, list):
        raise ValueError("gh pr list: no list")
    return [p for p in rows if isinstance(p, dict)]


FLEET_BRANCH = re.compile(r"claude/[\w.-]+/\d{4}-\d{2}-\d{2}-")   # claude/<host>/<date>-<topic>, the workflow's own shape
WIP = re.compile(r"\s*wip\b", re.I)   # the title the checkpoint hook gives the pull request it opens


def accounts(reg):
    """The GitHub logins this fleet opens pull requests as: the registry's `owner_account` and `machine_account`, in lower
    case. Empty where it names none."""
    said = [reg.get(k) for k in ("owner_account", "machine_account")] if isinstance(reg, dict) else []
    return {v.strip().lstrip("@").strip().lower() for v in said if isinstance(v, str)} - {""}


def ours(row, logins):
    """Whether the fleet made pull request ROW: a repo shared with a team lists everyone's. LOGINS: accounts(). By its
    author; a row kept from before authors were read goes by its branch, and so does another login's where the registry
    names one account of the two. Where it names none nothing tells them apart, and every one counts."""
    if not logins:
        return True
    who = row.get("author")
    who = who.get("login") if isinstance(who, dict) else None
    if isinstance(who, str) and who and (who.lower() in logins or len(logins) > 1):
        return who.lower() in logins
    return bool(FLEET_BRANCH.match(str(row.get("headRefName") or "")))


def waits(row):
    """Whether open pull request ROW is offered to be merged: no draft, and not the one a branch in progress keeps."""
    return not row.get("isDraft") and not WIP.match(str(row.get("title") or ""))


def own(top, fields, state, limit):
    """The pull requests of TOP's own origin, and in a fork's clone (an `upstream` remote) those this login opened there."""
    slug, up = origin_slug(top), origin_slug(top, "upstream")
    rows = listed(slug, fields, state, limit, top=top)
    return rows + (listed(up, fields, state, limit, top=top, search="author:@me") if slug and up not in (None, slug) else [])
