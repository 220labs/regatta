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


def own(top, fields, state, limit):
    """The pull requests of TOP's own origin, and in a fork's clone (an `upstream` remote) those this login opened there."""
    slug, up = origin_slug(top), origin_slug(top, "upstream")
    rows = listed(slug, fields, state, limit, top=top)
    return rows + (listed(up, fields, state, limit, top=top, search="author:@me") if slug and up not in (None, slug) else [])
