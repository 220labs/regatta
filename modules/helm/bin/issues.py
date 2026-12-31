"""helm issues — the GitHub Issues and Project home for ships, steps and jobs (docs/queue-issues-2026-11-14.md).

S2 builds `helm issues setup`:
  * `helm issues setup [--check] [--json]` — runs anywhere: checks the three config keys
    (`helm/ships-repo`, `helm/ships-project`, `helm/issues-host`) and the registry's
    `machine_account`, the 11 labels on the ships repo (`ship`, `step`, `job`, `jobs-day` and the
    7 states), the GitHub Project (`Status` with the 7 states, `Host` text field, `Ships` board view
    and `Steps` table view, no view or auto-add filter taking `job`, the machine account as a
    collaborator with `WRITER`), and the machine token's `project` scope (`ok`, `made`, `owed`, `FAIL`).
  * `helm issues setup --create [--json]` — the creating run under the owner's login
    (`regatta helm issues setup --create`): creates the missing labels, creates the Project (and
    writes `helm/ships-project`), links the ships repo, creates or updates the `Status` and `Host`
    fields, creates the `Ships` board view and `Steps` table view, and grants the machine account
    `WRITER` on the Project. Refuses in an unattended session or under the machine account's login.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

import helmlib

KIND_LABELS = (
    ("ship", "0969da", "A Course doc's whole plan"),
    ("step", "1a7f37", "A step of a ship"),
    ("job", "8250df", "One fleet-queue entry, put to end (no Project card)"),
    ("jobs-day", "0969da", "A day's jobs that implement no step (San Francisco day)"),
)

STATE_LABELS = (
    ("planned", "6e7781", "GRAY", "Waiting on dependencies or an open decision"),
    ("queued", "0969da", "BLUE", "In the dispatch queue"),
    ("claimed", "bf8700", "YELLOW", "Claimed by a host"),
    ("running", "bf8700", "YELLOW", "Worker session running"),
    ("landing", "bf8700", "ORANGE", "Built; in landing or CI"),
    ("stopped", "cf222e", "RED", "Waiting for an answer, failed, or stalled"),
    ("lost", "cf222e", "RED", "Claimed or running on a host that went dark"),
)
STATUS_OPTIONS = STATE_LABELS + (
    ("Done", "1a7f37", "GREEN", "Closed"),
)

LABELS = KIND_LABELS + tuple((n, c, d) for n, c, _, d in STATE_LABELS)
LABEL_NAMES = tuple(n for n, _, _ in LABELS)
STATE_NAMES = tuple(n for n, _, _, _ in STATE_LABELS)
STATUS_OPTION_NAMES = tuple(n for n, _, _, _ in STATUS_OPTIONS)
REQUIRED_VIEWS = (
    ("Ships", "BOARD_LAYOUT"),
    ("Steps", "TABLE_LAYOUT"),
)
KEYS = ("helm/ships-repo", "helm/ships-project", "helm/issues-host")

SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$", re.I)
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
TIMEOUT = 15
CHECK_ORDER = ("keys", "labels", "project", "fields", "views", "auto-add", "collaborator", "token")


def _common():
    return helmlib._common()


def config_dir():
    try:
        return Path(_common().CONFIG)
    except Exception:   # noqa: BLE001
        env = os.environ.get("REGATTA_CONFIG")
        return Path(os.path.expanduser(env)) if env else Path.home() / ".config" / "regatta"


def config_read_key(key):
    """(lines or None, why or None) for a config key."""
    try:
        return _common().config_read(key)
    except Exception:   # noqa: BLE001
        p = config_dir() / key
        if not p.exists() and not p.is_symlink():
            return None, None
        try:
            # as the core's config_read: every non-blank line, a '#' one included (one reader, one contract)
            lines = [ln.strip() for ln in p.read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
            return lines, None
        except (OSError, UnicodeDecodeError) as e:
            return None, str(e)


def config_write_key(key, value):
    p = config_dir() / key
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(str(value).strip() + "\n", encoding="utf-8")


def unattended():
    """The unattended env var set on this process, or None."""
    try:
        names = tuple(_common().UNATTENDED_NAMES)
    except Exception:   # noqa: BLE001
        names = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED")
    names = tuple(dict.fromkeys(names + ("AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_HOOK_NO_GITHUB")))
    return next((n for n in names if os.environ.get(n)), None)


def github_api():
    return (os.environ.get("HELM_GITHUB_API") or "https://api.github.com").rstrip("/")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Nothing is followed: urllib would send a redirected POST on as a GET, whose 200 reads as a write done, and a
    redirected read with no token, whose answers (a limit's too) are the anonymous caller's."""

    def redirect_request(self, *a, **k):
        return None


def request(method, url, headers, body=None):
    """(status, decoded JSON or None, lowercased response headers); status 0 when no answer came.
    Plain http is allowed to loopback only (a suite's stub); headers are unredirected so a redirect
    never carries the token to another host, and a redirect is the answer, never followed (a transferred issue's 301)."""
    if (os.environ.get("PLAN_NO_GH") or os.environ.get("CLAUDE_HOOK_NO_GITHUB")) and not os.environ.get("HELM_GITHUB_API"):
        return 0, None, {}
    u = urllib.parse.urlsplit(url)
    try:
        host = u.hostname
    except ValueError:
        host = None
    if not (u.scheme == "https" or (u.scheme == "http" and host in LOOPBACK and not u.username)):
        return 0, None, {}
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": "regatta-helm-issues"})
    for k, v in (headers or {}).items():
        req.add_unredirected_header(k, v)
    if data is not None and "Content-Type" not in (headers or {}):
        req.add_unredirected_header("Content-Type", "application/json")
    try:
        handlers = ([urllib.request.ProxyHandler({})] if host in LOOPBACK else []) + [NoRedirect]
        open_fn = urllib.request.build_opener(*handlers).open
        with open_fn(req, timeout=TIMEOUT) as r:
            raw = r.read()
            hdrs = {k.lower(): v for k, v in r.headers.items()} if r.headers else {}
            return r.status, (json.loads(raw) if raw else None), hdrs
    except urllib.error.HTTPError as e:
        hdrs = {k.lower(): v for k, v in e.headers.items()} if getattr(e, "headers", None) else {}
        try:
            raw = e.read()
            payload = json.loads(raw) if raw else None
        except Exception:   # noqa: BLE001
            payload = None
        return e.code, payload, hdrs
    except Exception:   # noqa: BLE001
        return 0, None, {}


def rest(method, path, body=None, tok=None):
    if not tok:
        return 0, None, {}
    hdrs = {
        "Authorization": "Bearer " + tok,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    return request(method, github_api() + path, hdrs, body)


def repository_labels(slug, tok):
    """Read every label page before deciding which required labels are missing."""
    labels = []
    page = 1
    while True:
        st, data, hdrs = rest("GET", "/repos/%s/labels?per_page=100&page=%d" % (slug, page), tok=tok)
        if st != 200 or not isinstance(data, list):
            return None, "GET /repos/%s/labels page %d answered %s" % (slug, page, st or "nothing")
        labels.extend(data)
        # Follow pages by number on this same endpoint, never send the token to a Link URL.
        has_next = re.search(r'<[^>]+>;\s*rel="next"', hdrs.get("link") or "")
        if not has_next and len(data) < 100:
            return labels, None
        page += 1


def graphql(query, variables=None, tok=None):
    if not tok:
        return 0, None
    payload = {"query": query}
    if variables:
        payload["variables"] = variables
    st, data, _ = request("POST", github_api() + "/graphql",
                          {"Authorization": "Bearer " + tok, "Accept": "application/json"}, payload)
    return st, data


def git_credentials():
    """[(user, token)] from git's credential file for github.com."""
    out = []
    home = Path(os.environ.get("HOME") or Path.home())
    try:
        lines = (home / ".git-credentials").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        m = re.match(r"https://([^:]+):([^@]+)@github\.com\s*$", line.strip())
        if m:
            out.append((urllib.parse.unquote(m.group(1)), urllib.parse.unquote(m.group(2))))
    return out


def gh_token(user=None):
    if (os.environ.get("PLAN_NO_GH") or os.environ.get("CLAUDE_HOOK_NO_GITHUB")) and not os.environ.get("HELM_GH"):
        return None
    gh = os.environ.get("HELM_GH") or "gh"
    cmd = [gh, "auth", "token"] + (["--user", user] if user else [])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def machine_token(machine_account=None):
    """The machine account's token, first found of: the HELM_MACHINE_TOKEN variable, git's credential file (matching machine_account),
    `gh auth token --user <machine_account>`; only when machine_account is unset does it fall back to
    unmatched credentials, GH_TOKEN/GITHUB_TOKEN, or default `gh auth token`."""
    if (os.environ.get("PLAN_NO_GH") or os.environ.get("CLAUDE_HOOK_NO_GITHUB")) and not os.environ.get("HELM_GITHUB_API"):
        return None
    if os.environ.get("HELM_MACHINE_TOKEN"):
        return os.environ["HELM_MACHINE_TOKEN"].strip()
    creds = git_credentials()
    if machine_account:
        for u, t in creds:
            if u.lower() == machine_account.lower():
                return t
        tok = gh_token(machine_account)
        if tok:
            return tok
        return None
    for _, t in creds:
        return t
    for var in ("GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(var):
            return os.environ[var].strip()
    return gh_token()


def owner_token(machine_account=None):
    """The owner's token for `--create` (and fallback reads): HELM_OWNER_TOKEN, GH_TOKEN/GITHUB_TOKEN,
    `gh auth token`, then git's credential file (preferring a login other than machine_account)."""
    if (os.environ.get("PLAN_NO_GH") or os.environ.get("CLAUDE_HOOK_NO_GITHUB")) and not os.environ.get("HELM_GITHUB_API"):
        return None
    for var in ("HELM_OWNER_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(var):
            return os.environ[var].strip()
    tok = gh_token()
    if tok:
        return tok
    creds = git_credentials()
    if machine_account:
        for u, t in creds:
            if u.lower() != machine_account.lower():
                return t
    return creds[0][1] if creds else None


def parse_project_spec(spec, default_owner=None, default_kind="user"):
    """Parse `user/<login>/<n>`, `org/<login>/<n>`, `<n>` (with default_owner), or a GitHub Project URL
    into `(graphql_root, kind, login, number, canonical_spec)` or None."""
    if not isinstance(spec, str) or not spec.strip():
        return None
    s = spec.strip()
    m = re.match(r"^https?://github\.com/(users|orgs)/([A-Za-z0-9_.-]+)/projects/(\d+)/?$", s)
    if m:
        kind = "user" if m.group(1) == "users" else "org"
        login, num = m.group(2), int(m.group(3))
        root = "user" if kind == "user" else "organization"
        return root, kind, login, num, "%s/%s/%d" % (kind, login, num)
    if s.isdigit() and int(s) > 0 and default_owner:
        num = int(s)
        kind = "org" if str(default_kind or "").lower() in ("org", "organization") else "user"
        root = "organization" if kind == "org" else "user"
        return root, kind, default_owner, num, "%s/%s/%d" % (kind, default_owner, num)
    parts = s.split("/")
    if len(parts) == 3 and parts[0] in ("user", "org") and re.match(r"^[A-Za-z0-9_.-]+$", parts[1]) and parts[2].isdigit() and int(parts[2]) > 0:
        kind, login, num = parts[0], parts[1], int(parts[2])
        root = "user" if kind == "user" else "organization"
        return root, kind, login, num, "%s/%s/%d" % (kind, login, num)
    return None


FILTER_WORD_RE = re.compile(r'''(?:[^\s"']+|"[^"]*"|'[^']*')+''')
LABEL_QUAL_RE = re.compile(
    r'(?<![\w-])(-?)label:((?:"[^"]+"|\'[^\']+\'|[^\s,]+)(?:,(?:"[^"]+"|\'[^\']+\'|[^\s,]+))*)',
    re.I,
)
LABEL_PART_RE = re.compile(r'"([^"]+)"|\'([^\']+)\'|([^,]+)')


def parse_label_clauses(filter_str):
    """(positive_clauses, excluded_labels): repeated qualifiers AND, comma alternatives OR."""
    pos, neg = [], set()
    if not isinstance(filter_str, str):
        return pos, neg
    for word in FILTER_WORD_RE.findall(filter_str):
        m = LABEL_QUAL_RE.fullmatch(word)
        if not m:
            continue
        sign, raw = m.group(1), m.group(2)
        labels = set()
        for pm in LABEL_PART_RE.finditer(raw):
            lbl = (pm.group(1) or pm.group(2) or pm.group(3) or "").strip().strip("\"'").lower()
            if lbl:
                labels.add(lbl)
        if sign == "-":
            neg.update(labels)
        else:
            pos.append(labels)
    return pos, neg


def parse_label_filter(filter_str):
    """The union of positive labels and the excluded labels (for callers that inspect names only)."""
    clauses, neg = parse_label_clauses(filter_str)
    return set().union(*clauses), neg


IS_QUAL_RE = re.compile(r"(-?)is:([A-Za-z_-]+(?:,[A-Za-z_-]+)*)", re.I)


def filter_allows_issues(filter_str):
    """Whether the filter's item-type qualifiers permit ordinary GitHub issues."""
    for word in FILTER_WORD_RE.findall(str(filter_str or "")):
        m = IS_QUAL_RE.fullmatch(word)
        if not m:
            continue
        values = set(m.group(2).lower().split(","))
        if m.group(1):
            if "issue" in values:
                return False
        elif values <= {"pr", "merged", "draft"}:
            return False
    return True


def filter_has_no_label(filter_str):
    """Whether an outer qualifier requires unlabelled items; quoted text is kept whole."""
    return any(word.lower() == "no:label" for word in FILTER_WORD_RE.findall(str(filter_str or "")))


def auto_add_takes_job(filter_str):
    """True when an auto-add workflow filter would match a `job` issue (D1-A: `job` has no auto-add).
    A job carries `job` and one state, or `job` alone once it closed completed. Each positive label clause must match that same label set;
    comma alternatives within a clause are OR, and exclusions may match none of its labels.
    `no:label` cannot match any job because every job is labelled."""
    if filter_str is None or not filter_allows_issues(filter_str):
        return False
    if filter_has_no_label(filter_str):
        return False
    clauses, neg = parse_label_clauses(str(filter_str))
    return any(not (labels & neg) and all(labels & clause for clause in clauses)
               for labels in [{"job"}] + [{"job", state} for state in STATE_NAMES])


def view_targets_job(view):
    """True when a Project view's filter would show `job` issues (`job` is a label with no view, D1-A).
    Judged by the filter alone: a view's name says nothing about what it shows."""
    if not isinstance(view, dict):
        return False
    # GitHub returns null or empty text for an unrestricted view.
    return auto_add_takes_job(view.get("filter") or "")


PROJECT_QUERY = """query($login: String!, $number: Int!) {
  %s(login: $login) {
    projectV2(number: $number) {
      id
      number
      title
      url
      closed
      items(first: 1, archivedStates: [ARCHIVED, NOT_ARCHIVED]) { totalCount }
      repositories(first: 50) { nodes { nameWithOwner } }
      fields(first: 50) {
        nodes {
          __typename
          ... on ProjectV2Field { id name dataType }
          ... on ProjectV2SingleSelectField { id name dataType options { id name color description } }
          ... on ProjectV2IterationField { id name dataType }
          ... on ProjectV2MultiSelectField { id name dataType }
        }
      }
      views(first: 50) {
        nodes { id name number layout filter }
      }
      workflows(first: 50) {
        nodes { id name number enabled }
      }
    }
  }
}"""

# GitHub's ProjectV2 has no collaborators field (the published schema, read 2026-11-15), so the machine
# account's access is read with its own token, whose viewerCanUpdate is true for a WRITER or an ADMIN.
MACHINE_ACCESS_QUERY = """query($login: String!, $number: Int!) {
  viewer { login }
  %s(login: $login) {
    projectV2(number: $number) { id viewerCanUpdate }
  }
}"""

REPO_QUERY = """query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    id
    nameWithOwner
    isPrivate
    hasIssuesEnabled
    owner { __typename id login }
  }
}"""

# createProjectV2 is not idempotent: a lost answer or a failed key write would make a rerun create a second
# Project, so --create looks for one already linked to the ships repo first, and once more after a lost answer.
LINKED_PROJECTS_QUERY = """query($owner: String!, $name: String!, $title: String!) {
  repository(owner: $owner, name: $name) {
    projectsV2(query: $title, first: 20) {
      nodes { number title closed owner { __typename ... on User { login } ... on Organization { login } } }
    }
  }
}"""

USER_QUERY = """query($login: String!) {
  user(login: $login) { id login }
}"""

CREATE_PROJECT_MUTATION = """mutation($ownerId: ID!, $title: String!, $repositoryId: ID) {
  createProjectV2(input: {ownerId: $ownerId, title: $title, repositoryId: $repositoryId}) {
    projectV2 { id number title url }
  }
}"""

LINK_REPO_MUTATION = """mutation($projectId: ID!, $repositoryId: ID!) {
  linkProjectV2ToRepository(input: {projectId: $projectId, repositoryId: $repositoryId}) {
    repository { id nameWithOwner }
  }
}"""

CREATE_FIELD_MUTATION = """mutation($input: CreateProjectV2FieldInput!) {
  createProjectV2Field(input: $input) {
    projectV2Field {
      __typename
      ... on ProjectV2Field { id name dataType }
      ... on ProjectV2SingleSelectField { id name dataType options { id name color } }
    }
  }
}"""

UPDATE_FIELD_MUTATION = """mutation($input: UpdateProjectV2FieldInput!) {
  updateProjectV2Field(input: $input) {
    projectV2Field {
      __typename
      ... on ProjectV2SingleSelectField { id name dataType options { id name color } }
    }
  }
}"""

CREATE_VIEW_MUTATION = """mutation($input: CreateProjectV2ViewInput!) {
  createProjectV2View(input: $input) {
    projectV2View { id name number layout filter }
  }
}"""

UPDATE_VIEW_MUTATION = """mutation($input: UpdateProjectV2ViewInput!) {
  updateProjectV2View(input: $input) {
    projectV2View { id name number layout filter }
  }
}"""

UPDATE_COLLAB_MUTATION = """mutation($projectId: ID!, $userId: ID!) {
  updateProjectV2Collaborators(input: {
    projectId: $projectId,
    collaborators: [{userId: $userId, role: WRITER}]
  }) {
    clientMutationId
  }
}"""


def gql_errors(data):
    if not isinstance(data, dict):
        return ["no GraphQL data"]
    errs = data.get("errors")
    if not isinstance(errs, list) or not errs:
        return []
    return [e if isinstance(e, dict) else {"message": str(e)} for e in errs]


def is_scope_refusal(errs):
    kinds = {str(e.get("type") or "") for e in errs if isinstance(e, dict)}
    msgs = " ".join(str(e.get("message") or "") for e in errs if isinstance(e, dict)).lower()
    return bool(kinds & {"INSUFFICIENT_SCOPES", "FORBIDDEN"} or "not accessible" in msgs or "scope" in msgs)


def linked_projects(owner_name, repo_name, title, owner_login, tok):
    """(numbers, why, scope): open Projects titled exactly `title`, owned by owner_login and linked to the repo;
    on a failed read numbers is None, why says so and scope is True when the token lacks the project scope."""
    st, data = graphql(LINKED_PROJECTS_QUERY, {"owner": owner_name, "name": repo_name, "title": title}, tok=tok)
    if st != 200 or not isinstance(data, dict):
        return None, "GitHub GraphQL answered %s" % (st or "nothing"), False
    errs = gql_errors(data)
    if errs:
        return None, str(errs[0].get("message") or errs[0].get("type") or "refused"), is_scope_refusal(errs)
    repo = (data.get("data") or {}).get("repository") if isinstance(data.get("data"), dict) else None
    conn = repo.get("projectsV2") if isinstance(repo, dict) else None
    if not isinstance(conn, dict) or not isinstance(conn.get("nodes"), list):
        return None, "no repository.projectsV2 in GitHub's answer", False
    nums = []
    for n in conn["nodes"]:
        if not isinstance(n, dict) or n.get("closed") or n.get("title") != title:
            continue
        if str(((n.get("owner") or {}).get("login")) or "").lower() != str(owner_login).lower():
            continue
        try:
            nums.append(int(n.get("number")))
        except (TypeError, ValueError):
            continue
    return sorted(set(nums)), None, False


def fetch_project(parsed, tok):
    """(project_dict or None, state_word, why) where state_word is 'ok', 'missing', 'scope', or 'error'."""
    root, _kind, login, number, _canon = parsed
    st, data = graphql(PROJECT_QUERY % root, {"login": login, "number": number}, tok=tok)
    if st in (401, 403):
        return None, "error", "GitHub GraphQL answered %d" % st
    if st != 200 or not isinstance(data, dict):
        return None, "error", "GitHub GraphQL answered %s" % (st or "nothing")
    errs = gql_errors(data)
    if errs:
        if is_scope_refusal(errs):
            return None, "scope", "token lacks project scope (%s)" % (errs[0].get("type") or errs[0].get("message") or "refused")
        if any(str(e.get("type") or "") == "NOT_FOUND" or "could not resolve" in str(e.get("message") or "").lower() for e in errs):
            return None, "missing", "Project %s not found on GitHub" % _canon
        return None, "error", str(errs[0].get("message") or errs[0].get("type") or "GraphQL error")
    if not isinstance(data.get("data"), dict):
        return None, "error", "GitHub GraphQL answered no data"
    owner_obj = data["data"].get(root)
    proj = owner_obj.get("projectV2") if isinstance(owner_obj, dict) else None
    if not isinstance(proj, dict) or not proj.get("id"):
        return None, "missing", "Project %s not found on GitHub" % _canon
    return proj, "ok", None


def machine_can_update(parsed, mtok, machine_acct):
    """True or False when the machine account's own token reads whether it may update the Project; None when
    unread. Only a token that is the machine account's speaks for it, and a Project it cannot see reads False
    (no role) only where the token's scopes show it could read Projects: otherwise unseen is unread."""
    if not parsed or not mtok or not machine_acct:
        return None
    root, _kind, login, number, _canon = parsed
    st, data, hdrs = request("POST", github_api() + "/graphql",
                             {"Authorization": "Bearer " + mtok, "Accept": "application/json"},
                             {"query": MACHINE_ACCESS_QUERY % root, "variables": {"login": login, "number": number}})
    if st != 200 or not isinstance(data, dict):
        return None
    viewer = ((data.get("data") or {}).get("viewer") or {}) if isinstance(data.get("data"), dict) else {}
    if str(viewer.get("login") or "").lower() != machine_acct.lower():
        return None
    errs = gql_errors(data)
    if errs and is_scope_refusal(errs):
        return None
    scopes = {x.strip().lower() for x in str((hdrs or {}).get("x-oauth-scopes") or "").split(",") if x.strip()}
    can_read_projects = bool(scopes & {"project", "read:project"})
    owner_obj = data["data"].get(root)
    proj = owner_obj.get("projectV2") if isinstance(owner_obj, dict) else None
    if errs or not isinstance(proj, dict):
        unseen = not errs or any(str(e.get("type") or "") == "NOT_FOUND"
                                 or "could not resolve" in str(e.get("message") or "").lower() for e in errs)
        return False if unseen and can_read_projects else None
    can = proj.get("viewerCanUpdate")
    return can if isinstance(can, bool) else None


def check_machine_token_scope(mtok, machine_account=None):
    """(status, detail) for the machine token's `project` scope."""
    if not mtok:
        if machine_account:
            return "owed", "no token found for machine account %s" % machine_account
        return "owed", "no machine token found"
    st, data, hdrs = rest("GET", "/user", tok=mtok)
    if st in (401, 403):
        return "FAIL", "GitHub REST answered %d for the machine token" % st
    if st == 0 or not isinstance(data, dict):
        return "FAIL", "GitHub REST did not answer for the machine token"
    login = str(data.get("login") or "")
    if machine_account and login.lower() != machine_account.lower():
        return "FAIL", "machine token authenticated as %s, expected machine_account %s" % (login or "unknown", machine_account)
    if "x-oauth-scopes" in hdrs:
        raw_scopes = hdrs.get("x-oauth-scopes") or ""
        scopes = {s.strip().lower() for s in raw_scopes.split(",") if s.strip()}
        if "project" not in scopes:
            if "read:project" in scopes:
                return "owed", "machine token (%s) has read:project only (X-OAuth-Scopes: %s); needs project scope" % (login or "token", raw_scopes)
            return "owed", "machine token (%s) lacks project scope (X-OAuth-Scopes: %s)" % (login or "token", raw_scopes or "none")
    gst, gdata = graphql("query { viewer { login projectsV2(first: 1) { totalCount } } }", tok=mtok)
    if gst in (401, 403):
        return "FAIL", "GitHub GraphQL answered %d for the machine token" % gst
    if gst != 200 or not isinstance(gdata, dict):
        return "FAIL", "GitHub GraphQL answered %s for the machine token" % (gst or "nothing")
    errs = gql_errors(gdata)
    if errs:
        if is_scope_refusal(errs):
            return "owed", "machine token (%s) lacks project scope (%s)" % (login or "token", errs[0].get("type") or "refused")
        return "FAIL", "GitHub GraphQL error for the machine token (%s)" % (errs[0].get("message") or errs[0].get("type") or "error")
    viewer = (gdata.get("data") or {}).get("viewer") if isinstance(gdata.get("data"), dict) else None
    if not isinstance(viewer, dict) or not isinstance(viewer.get("projectsV2"), dict):
        return "FAIL", "GitHub GraphQL answered no viewer.projectsV2 for the machine token"
    vlogin = str(viewer.get("login") or "")
    if machine_account and vlogin and vlogin.lower() != machine_account.lower():
        return "FAIL", "machine token viewer is %s, expected machine_account %s" % (vlogin, machine_account)
    who = vlogin or login or "machine account"
    if "x-oauth-scopes" not in hdrs:
        return "owed", "%s token can read Projects; write permission is unverified (no X-OAuth-Scopes header)" % who
    return "ok", "%s token has project scope" % who


def auto_add_records(lines):
    """Each line is `<workflow name>: <filter>`, split at the first colon followed by whitespace.
    Bare filters are still judged, but cannot vouch for any workflow. Lines are never joined: a
    word-split filter must not become a safe record for a workflow whose filter GraphQL cannot read."""
    records = []
    for ln in lines or ():
        if not isinstance(ln, str) or not ln.strip():
            continue
        parts = re.split(r":\s+", ln.strip(), maxsplit=1)
        records.append((parts[0].strip(), parts[1].strip()) if len(parts) == 2 else (None, parts[0]))
    return records


# Project workflows that never add an item. GraphQL shows a workflow's name and enabled flag, never its
# filter, and a duplicated auto-add workflow takes any name (GitHub's docs), so every other enabled
# workflow is owed until helm/auto-add records it by name.
NON_ADDING_WORKFLOWS = frozenset(n.lower() for n in (
    "Item closed", "Item reopened", "Item added to project", "Pull request merged",
    "Pull request linked to issue", "Code changes requested", "Code review approved",
    "Auto-archive items", "Auto-close issue",
))


def check_auto_add(proj):
    """(status, detail) for the Project's auto-add workflows (`job` has no auto-add, D1-A)."""
    bad = []
    unverified = []
    cfg_lines, cfg_why = config_read_key("helm/auto-add")
    if cfg_why:
        return "FAIL", "helm/auto-add unreadable (%s)" % cfg_why
    records = auto_add_records(cfg_lines)
    recorded_names = {name.lower() for name, _ in records if name}   # GitHub's own names compare by case too
    for name, f in records:
        if auto_add_takes_job(f):
            bad.append("helm/auto-add %sfilter %r" % ("%r " % name if name else "", f))
    if isinstance(proj, dict):
        wfs = ((proj.get("workflows") or {}).get("nodes") or []) if isinstance(proj.get("workflows"), dict) else []
        for wf in wfs:
            if not isinstance(wf, dict) or wf.get("enabled") is False:
                continue
            name = str(wf.get("name") or "workflow").strip()
            if name.lower() == "auto-add sub-issues to project":
                # S3 files jobs as sub-issues: this workflow adds them regardless of recorded filters.
                bad.append("enabled %r workflow" % name)
            elif name.lower() not in NON_ADDING_WORKFLOWS and name.lower() not in recorded_names:
                unverified.append(name)
    if bad:
        sub = any("sub-issues" in b for b in bad)
        return "FAIL", "auto-add would take a job issue (%s; D1-A: job has no auto-add)%s" % (
            ", ".join(bad), "; turn it off in the Project's Workflows, then run --check" if sub else "")
    if unverified:
        return "owed", "enabled workflows that may add items (%s) have no filter in GraphQL; record each in helm/auto-add as '<workflow name>: <filter>'" % ", ".join(unverified)
    if proj is None:
        return "owed", "Project not yet read"
    return "ok", "no auto-add filter takes job"


def evaluate(create=False):
    """Run `--check` or `--create` and return the structured result dict."""
    checks = {}
    reg_torn = False
    reg = {}
    try:
        reg, reg_torn = _common().read_registry()
        reg = reg or {}
    except Exception:   # noqa: BLE001
        reg, reg_torn = {}, False
    machine_acct = reg.get("machine_account") if isinstance(reg.get("machine_account"), str) and reg.get("machine_account").strip() else None

    # 1. Keys (read and validate first; defer writing seeded keys until --create preconditions hold)
    key_problems = []
    key_owed = []
    key_made = []
    key_ok = []
    seed_ships_repo = None
    seed_issues_host = None
    if reg_torn:
        key_problems.append("registry repos.json cannot be read")

    repo_lines, repo_why = config_read_key("helm/ships-repo")
    ships_repo = None
    if repo_why:
        key_problems.append("helm/ships-repo unreadable (%s)" % repo_why)
    elif not repo_lines:
        if create:
            lb_lines, lb_why = config_read_key("helm/logbook-repo")
            if not lb_why and lb_lines and len(lb_lines) == 1 and SLUG_RE.match(lb_lines[0]):
                ships_repo = lb_lines[0]
                seed_ships_repo = ships_repo
            else:
                key_owed.append("helm/ships-repo")
        else:
            key_owed.append("helm/ships-repo")
    elif len(repo_lines) != 1 or not SLUG_RE.match(repo_lines[0]):
        key_problems.append("helm/ships-repo must be one <owner>/<repo> line")
    else:
        ships_repo = repo_lines[0]
        key_ok.append("helm/ships-repo=%s" % ships_repo)

    repo_owner = ships_repo.split("/", 1)[0] if ships_repo else None

    host_lines, host_why = config_read_key("helm/issues-host")
    issues_host = None
    role, role_host, role_line = _common().role_host("desk")   # a line beats the key, as in the writer's config()
    if role == "closed":
        key_problems.append("helm/issues-host: %s" % role_line)
    elif role:
        issues_host = role_host
    elif host_why:
        key_problems.append("helm/issues-host unreadable (%s)" % host_why)
    elif not host_lines:
        if create:
            ops_lines, _ = config_read_key("lighthouse/ops-host")
            cand = ops_lines[0] if ops_lines and len(ops_lines) == 1 else None
            if not cand:
                try:
                    cand = _common().host_name()
                except Exception:   # noqa: BLE001
                    cand = None
            if cand and HOST_RE.match(cand):
                issues_host = cand.lower()
                seed_issues_host = issues_host
            else:
                key_owed.append("helm/issues-host")
        else:
            key_owed.append("helm/issues-host")
    elif len(host_lines) != 1 or not HOST_RE.match(host_lines[0]):
        key_problems.append("helm/issues-host must be one host name")
    else:
        issues_host = host_lines[0].lower()

    # One membership check for configured hosts and both seeding roads, before any key/resource write.
    if role_host:   # `regatta check` judges the line's hosts, a node's among them
        key_ok.append("helm/issues-host: the registry's role desk names %s" % role_host)
    elif issues_host:
        fleet_hosts, fleet_why = config_read_key("lighthouse/hosts")
        if fleet_why:
            key_problems.append("lighthouse/hosts unreadable (%s); cannot validate helm/issues-host" % fleet_why)
        elif fleet_hosts is not None and issues_host not in [h.lower() for h in fleet_hosts]:
            key_problems.append("helm/issues-host names %s, which lighthouse/hosts does not list" % issues_host)
        elif not seed_issues_host:
            key_ok.append("helm/issues-host=%s" % issues_host)

    proj_lines, proj_why = config_read_key("helm/ships-project")
    parsed_proj = None
    proj_bare_num = False
    if proj_why:
        key_problems.append("helm/ships-project unreadable (%s)" % proj_why)
    elif not proj_lines:
        key_owed.append("helm/ships-project")
    elif len(proj_lines) != 1:
        key_problems.append("helm/ships-project must be one line")
    else:
        proj_bare_num = proj_lines[0].strip().isdigit()
        parsed_proj = parse_project_spec(proj_lines[0], default_owner=repo_owner)
        if not parsed_proj and proj_bare_num and not repo_owner:
            key_owed.append("helm/ships-project (a bare number needs helm/ships-repo)")
        elif not parsed_proj:
            key_problems.append("helm/ships-project %r is not user/<login>/<n> or org/<login>/<n>" % proj_lines[0])
        else:
            key_ok.append("helm/ships-project=%s" % parsed_proj[4])

    if not machine_acct and not reg_torn:
        key_owed.append("machine_account in repos.json")
    elif machine_acct:
        key_ok.append("machine_account=%s" % machine_acct)

    # Caller verification and repository ownership check for --create before any writes or label creation
    otok = owner_token(machine_acct) if create else (owner_token(machine_acct) or machine_token(machine_acct))
    mtok = machine_token(machine_acct)
    caller_login = None
    repo_id = None
    owner_id = None
    owner_kind = "user"
    owner_login = repo_owner
    if create:
        if not otok:
            return _finish("create", {
                "keys": {"status": "FAIL", "detail": "no GitHub token for --create; run under the owner's login"},
            })
        ust, udata, _ = rest("GET", "/user", tok=otok)
        if ust != 200 or not isinstance(udata, dict) or not udata.get("login"):
            return _finish("create", {
                "keys": {"status": "FAIL", "detail": "GitHub /user answered %s for --create token" % (ust or "nothing")},
            })
        caller_login = str(udata["login"])
        if machine_acct and caller_login.lower() == machine_acct.lower():
            return _finish("create", {
                "keys": {"status": "FAIL", "detail": "logged in as %s (the machine account); run under the owner's login" % caller_login},
            })
        create_owed = [k for k in key_owed if k != "helm/ships-project"]
        if key_problems or create_owed or not ships_repo or not issues_host or not machine_acct:
            why_keys = "; ".join(key_problems) if key_problems else ("missing: " + ", ".join(create_owed))
            checks["keys"] = {"status": "FAIL", "detail": why_keys}
            checks["labels"] = {"status": "FAIL", "detail": "cannot create labels: " + why_keys}
            checks["project"] = {"status": "FAIL", "detail": "cannot create Project: " + why_keys}
            checks["fields"] = {"status": "FAIL", "detail": checks["project"]["detail"]}
            checks["views"] = {"status": "FAIL", "detail": checks["project"]["detail"]}
            aa_status, aa_detail = check_auto_add(None)
            checks["auto-add"] = {"status": "FAIL", "detail": aa_detail if aa_status == "FAIL" else checks["project"]["detail"]}
            checks["collaborator"] = {"status": "FAIL", "detail": checks["project"]["detail"]}
            t_status, t_detail = check_machine_token_scope(mtok, machine_acct)
            checks["token"] = {"status": t_status, "detail": t_detail}
            return _finish("create", checks)

    # Both modes verify privacy and Issues, including canonical Project specs, before any write.
    if ships_repo and otok:
        owner_name, repo_name = ships_repo.split("/", 1)
        rst, rdata = graphql(REPO_QUERY, {"owner": owner_name, "name": repo_name}, tok=otok)
        errs = gql_errors(rdata) if rst == 200 and isinstance(rdata, dict) else [{"message": "HTTP %s or unreadable data" % (rst or 0)}]
        repo_data = rdata.get("data") if isinstance(rdata, dict) else None
        repo_node = repo_data.get("repository") if isinstance(repo_data, dict) else None
        why_repo = None
        repo_status = "FAIL"
        if errs or not isinstance(repo_node, dict) or not repo_node.get("id"):
            why_repo = "cannot resolve repository %s (%s)" % (ships_repo, errs[0].get("message") if errs else "not found")
        elif repo_node.get("isPrivate") is not True:
            why_repo = ("repository %s is public; helm/ships-repo must be private" % ships_repo
                        if repo_node.get("isPrivate") is False else
                        "cannot verify repository %s is private" % ships_repo)
        elif repo_node.get("hasIssuesEnabled") is not True:
            repo_status = "owed"
            why_repo = ("repository %s has Issues disabled; enable Issues in Settings > General > Features" % ships_repo
                        if repo_node.get("hasIssuesEnabled") is False else
                        "cannot verify repository %s has Issues enabled; check Settings > General > Features" % ships_repo)
        if why_repo:
            checks["keys"] = _keys_check(key_problems, key_owed, [], key_ok)
            checks["labels"] = {"status": repo_status, "detail": why_repo}
            checks["project"] = {"status": repo_status, "detail": why_repo}
            checks["fields"] = {"status": repo_status, "detail": why_repo}
            checks["views"] = {"status": repo_status, "detail": why_repo}
            aa_status, aa_detail = check_auto_add(None)
            checks["auto-add"] = {"status": "FAIL" if aa_status == "FAIL" else repo_status,
                                  "detail": aa_detail if aa_status == "FAIL" else why_repo}
            checks["collaborator"] = {"status": repo_status, "detail": why_repo}
            t_status, t_detail = check_machine_token_scope(mtok, machine_acct)
            checks["token"] = {"status": t_status, "detail": t_detail}
            return _finish("create" if create else "check", checks)

    if create:
        repo_id = repo_node["id"]
        owner_node = repo_node.get("owner") or {}
        owner_id = owner_node.get("id")
        owner_typename = str(owner_node.get("__typename") or "User")
        owner_login = str(owner_node.get("login") or owner_name)
        owner_kind = "org" if owner_typename.lower().startswith("org") else "user"
        if owner_kind == "user" and caller_login and caller_login.lower() != owner_login.lower():
            return _finish("create", {
                "keys": {"status": "FAIL", "detail": "logged in as %s, not %s (the owner of %s)" % (caller_login, owner_login, ships_repo)},
            })
        if proj_bare_num and proj_lines:
            old_canon = parsed_proj[4] if parsed_proj else None
            parsed_proj = parse_project_spec(proj_lines[0], default_owner=owner_login, default_kind=owner_kind)
            if parsed_proj and old_canon:
                key_ok = [("helm/ships-project=%s" % parsed_proj[4]) if x == ("helm/ships-project=%s" % old_canon) else x for x in key_ok]
        if seed_ships_repo:
            config_write_key("helm/ships-repo", seed_ships_repo)
            key_made.append("helm/ships-repo=%s" % seed_ships_repo)
        if seed_issues_host:
            config_write_key("helm/issues-host", seed_issues_host)
            key_made.append("helm/issues-host=%s" % seed_issues_host)
    elif proj_bare_num and proj_lines and ships_repo and otok:
        if isinstance(repo_node, dict):
            owner_node = repo_node.get("owner") or {}
            owner_typename = str(owner_node.get("__typename") or "User")
            owner_login = str(owner_node.get("login") or owner_name)
            owner_kind = "org" if owner_typename.lower().startswith("org") else "user"
            old_canon = parsed_proj[4] if parsed_proj else None
            parsed_proj = parse_project_spec(proj_lines[0], default_owner=owner_login, default_kind=owner_kind)
            if parsed_proj and old_canon:
                key_ok = [("helm/ships-project=%s" % parsed_proj[4]) if x == ("helm/ships-project=%s" % old_canon) else x for x in key_ok]

    # 2. Labels on ships_repo
    if key_problems and not ships_repo:
        checks["labels"] = {"status": "FAIL", "detail": "cannot check labels: " + "; ".join(key_problems)}
    elif not ships_repo:
        checks["labels"] = {"status": "owed", "detail": "helm/ships-repo not set"}
    elif not otok:
        checks["labels"] = {"status": "FAIL" if create else "owed", "detail": "no GitHub token to read %s labels" % ships_repo}
    else:
        ldata, labels_why = repository_labels(ships_repo, otok)
        if labels_why:
            checks["labels"] = {"status": "FAIL", "detail": labels_why}
        else:
            have = {str(item.get("name") or "").lower(): str(item.get("name") or "")
                    for item in ldata if isinstance(item, dict) and item.get("name")}
            missing = [(n, c, d) for n, c, d in LABELS if n.lower() not in have]
            if not missing:
                checks["labels"] = {
                    "status": "ok",
                    "detail": "%d of %d on %s (%s)" % (len(LABELS), len(LABELS), ships_repo, ", ".join(LABEL_NAMES)),
                    "present": list(LABEL_NAMES),
                    "missing": [],
                    "made": [],
                }
            elif not create:
                miss_names = [n for n, _, _ in missing]
                checks["labels"] = {
                    "status": "owed",
                    "detail": "missing %d of %d on %s: %s" % (len(miss_names), len(LABELS), ships_repo, ", ".join(miss_names)),
                    "present": [n for n in LABEL_NAMES if n.lower() in have],
                    "missing": miss_names,
                    "made": [],
                }
            else:
                made_labels = []
                failed_label = None
                for n, c, d in missing:
                    pst, _pdata, _ = rest("POST", "/repos/%s/labels" % ships_repo,
                                          {"name": n, "color": c, "description": d}, tok=otok)
                    if pst in (200, 201):
                        made_labels.append(n)
                    else:
                        failed_label = "%s (HTTP %s)" % (n, pst or "0")
                        break
                if failed_label:
                    checks["labels"] = {"status": "FAIL", "detail": "failed to create label %s on %s" % (failed_label, ships_repo)}
                else:
                    checks["labels"] = {
                        "status": "made",
                        "detail": "created %d label%s on %s: %s" % (len(made_labels), "" if len(made_labels) == 1 else "s",
                                                                    ships_repo, ", ".join(made_labels)),
                        "present": list(LABEL_NAMES),
                        "missing": [],
                        "made": made_labels,
                    }

    # 3. Project, fields, views, auto-add, collaborator
    proj_obj = None
    proj_made = False
    proj_adopted = False   # an item-less Project an earlier run made and never wrote the key for
    proj_created = False   # the blind collaborator grant is this new Project's only; Status and view repairs also run on an item-less Project
    if create:
        if parsed_proj:
            proj_obj, pstate, pwhy = fetch_project(parsed_proj, otok)
            if pstate != "ok":
                checks["project"] = {"status": "FAIL", "detail": pwhy}
            elif proj_obj.get("closed"):
                checks["project"] = {"status": "owed", "detail": "Project %s is closed; reopen it" % parsed_proj[4]}
                proj_obj = None
        if proj_obj is None and "project" not in checks:
            title = os.environ.get("HELM_PROJECT_TITLE") or "Ships"
            rname = ships_repo.split("/", 1)[1]

            def adoptable(number):
                """None when the linked Project `number` holds no item, archived ones counted; else why not."""
                cspec = "%s/%s/%d" % (owner_kind, owner_login, number)
                cobj, _cstate, cwhy = fetch_project(parse_project_spec(cspec), otok)
                if not isinstance(cobj, dict):
                    return "could not read Project %s, linked to %s (%s); rerun --create" % (cspec, ships_repo, cwhy)
                ccount = (cobj.get("items") or {}).get("totalCount")
                if ccount != 0:
                    return ("Project %d %r (%s items) is already linked to %s; write %s to helm/ships-project to use it,"
                            " or rename or unlink it" % (number, title, ccount, ships_repo, cspec))
                return None

            num = None
            found, fwhy, fscope = linked_projects(owner_name, rname, title, owner_login, otok)
            if found is None:
                checks["project"] = {"status": "FAIL", "detail": "could not look for a %r Project already linked to %s"
                                     " (%s); %s" % (title, ships_repo, fwhy,
                                                    "the owner's token lacks the project scope (gh auth refresh -s"
                                                    " project), then rerun --create" if fscope else "rerun --create")}
            elif len(found) > 1:
                checks["project"] = {"status": "FAIL", "detail": "%d open %r Projects are linked to %s (%s); set"
                                     " helm/ships-project to the one to keep" % (len(found), title, ships_repo,
                                                                                ", ".join(map(str, found)))}
            elif found:
                # Adopt only what an earlier run left: an item-less Project (archived items counted), since items
                # arrive only once the key exists. A filled one is the owner's, never rewritten under them.
                why_not = adoptable(found[0])
                if why_not:
                    checks["project"] = {"status": "FAIL", "detail": why_not}
                else:
                    num = found[0]
                    proj_adopted = True
            else:
                cst, cdata = graphql(CREATE_PROJECT_MUTATION,
                                     {"ownerId": owner_id, "title": title, "repositoryId": repo_id}, tok=otok)
                cerrs = gql_errors(cdata) if cst == 200 else [{"message": "HTTP %s" % (cst or 0)}]
                cnode = (((cdata or {}).get("data") or {}).get("createProjectV2") or {}).get("projectV2") if isinstance((cdata or {}).get("data"), dict) else None
                if not cerrs and isinstance(cnode, dict) and cnode.get("id") and cnode.get("number"):
                    num = int(cnode["number"])
                    proj_created = True
                elif cst != 200:
                    # a lost answer: GitHub may have made it; look once more, never create again
                    # The one match may still be the owner's (an index that lagged the first look, a link made
                    # meanwhile): it passes the same item-less test, and is adopted, never taken as this run's.
                    again, _awhy, _ascope = linked_projects(owner_name, rname, title, owner_login, otok)
                    if again and len(again) == 1:
                        why_not = adoptable(again[0])
                        if why_not:
                            checks["project"] = {"status": "FAIL", "detail": why_not}
                        else:
                            num = again[0]
                            proj_adopted = True
                if num is None and "project" not in checks:
                    checks["project"] = {"status": "FAIL", "detail": "createProjectV2 failed (%s)" % (cerrs[0].get("message") if cerrs else "no projectV2")}
            if num is not None:
                canon = "%s/%s/%d" % (owner_kind, owner_login, num)
                try:
                    config_write_key("helm/ships-project", canon)
                except OSError as e:
                    checks["project"] = {"status": "FAIL", "detail": "%s exists; could not write helm/ships-project"
                                         " (%s): write %s there, or rerun --create" % (canon, e, canon)}
                parsed_proj = parse_project_spec(canon)
            if num is not None and "project" not in checks:
                if "helm/ships-project" in key_owed:
                    key_owed.remove("helm/ships-project")
                key_made.append("helm/ships-project=%s" % canon)
                proj_made = True
                proj_obj, _pstate, _pwhy = fetch_project(parsed_proj, otok)
                if proj_obj is None:
                    # verify, then retry once; never judge fields or views from a made-up Project
                    proj_obj, _pstate, _pwhy = fetch_project(parsed_proj, otok)
                if proj_obj is None:
                    checks["project"] = {"status": "FAIL", "detail": "created %s, could not re-read it (%s); rerun"
                                         " --create" % (canon, _pwhy)}
        if proj_obj is not None and repo_id:
            linked = [str(n.get("nameWithOwner") or "").lower()
                      for n in ((proj_obj.get("repositories") or {}).get("nodes") or []) if isinstance(n, dict)]
            if ships_repo.lower() not in linked:
                lst, ldata = graphql(LINK_REPO_MUTATION, {"projectId": proj_obj["id"], "repositoryId": repo_id}, tok=otok)
                lerrs = gql_errors(ldata) if lst == 200 else [{"message": "HTTP %s" % (lst or 0)}]
                if lerrs:
                    checks["project"] = {"status": "FAIL", "detail": "linkProjectV2ToRepository failed (%s)" % lerrs[0].get("message")}
                else:
                    proj_made = True
            if "project" not in checks:
                checks["project"] = {
                    "status": "made" if proj_made else "ok",
                    "detail": "%s (%r, linked to %s)%s" % (parsed_proj[4], proj_obj.get("title") or "Ships", ships_repo,
                                                           "; adopted: an earlier run's, its key never written"
                                                           if proj_adopted else ""),
                    "spec": parsed_proj[4],
                    "id": proj_obj.get("id"),
                }

    # Finalize keys check status now that --create may have written helm/ships-project
    checks["keys"] = _keys_check(key_problems, key_owed, key_made, key_ok)

    if not create:
        if not parsed_proj:
            status_word = "FAIL" if any("helm/ships-project" in p for p in key_problems) else "owed"
            checks["project"] = {"status": status_word, "detail": "helm/ships-project not set" if status_word == "owed" else "helm/ships-project invalid"}
        elif not otok:
            checks["project"] = {"status": "owed", "detail": "no GitHub token to read Project %s" % parsed_proj[4]}
        else:
            proj_obj, pstate, pwhy = fetch_project(parsed_proj, otok)
            if pstate in ("missing", "scope"):
                checks["project"] = {"status": "owed", "detail": pwhy}
            elif pstate == "error":
                checks["project"] = {"status": "FAIL", "detail": pwhy}
            elif proj_obj.get("closed"):
                checks["project"] = {"status": "owed", "detail": "Project %s is closed; reopen it" % parsed_proj[4]}
                proj_obj = None
            else:
                repos_nodes = ((proj_obj.get("repositories") or {}).get("nodes")
                               if isinstance(proj_obj.get("repositories"), dict) else None)
                if isinstance(repos_nodes, list) and ships_repo:
                    linked = {str(n.get("nameWithOwner") or "").lower() for n in repos_nodes if isinstance(n, dict)}
                    if ships_repo.lower() not in linked:
                        checks["project"] = {"status": "owed", "detail": "Project %s is not linked to %s" % (parsed_proj[4], ships_repo)}
                if "project" not in checks:
                    checks["project"] = {
                        "status": "ok",
                        "detail": "%s (%r)" % (parsed_proj[4], proj_obj.get("title") or "Ships"),
                        "spec": parsed_proj[4],
                        "id": proj_obj.get("id"),
                    }

    # Fields, views, auto-add, collaborator
    if proj_obj is None:
        base_status = "FAIL" if checks.get("project", {}).get("status") == "FAIL" else "owed"
        why_proj = checks.get("project", {}).get("detail") or "Project not available"
        checks.setdefault("fields", {"status": base_status, "detail": why_proj})
        checks.setdefault("views", {"status": base_status, "detail": why_proj})
        aa_status, aa_detail = check_auto_add(None)
        checks.setdefault("auto-add", {"status": aa_status if aa_status == "FAIL" else base_status,
                                       "detail": aa_detail if aa_status == "FAIL" else why_proj})
        checks.setdefault("collaborator", {"status": base_status, "detail": why_proj})
    else:
        # On a Project with no items a Status option rewrite (keeping the owner's options) and GitHub's default
        # view turned into Steps lose nothing, so a rerun can finish what a broken creating run left; the blind
        # grant stays this run's own.
        items = proj_obj.get("items") if isinstance(proj_obj.get("items"), dict) else {}
        empty = proj_created or items.get("totalCount") == 0
        checks["fields"], field_ids = _handle_fields(proj_obj, create=create, tok=otok, fresh=empty,
                                                     created=proj_created)
        checks["views"] = _handle_views(proj_obj, field_ids, create=create, tok=otok, fresh=empty,
                                        created=proj_created)
        aa_status, aa_detail = check_auto_add(proj_obj)
        checks["auto-add"] = {"status": aa_status, "detail": aa_detail}
        mcan = machine_can_update(parsed_proj, mtok, machine_acct)
        checks["collaborator"] = _handle_collaborator(proj_obj, machine_acct, mcan, create=create, tok=otok,
                                                      fresh=proj_created)

    # 4. Machine token project scope
    t_status, t_detail = check_machine_token_scope(mtok, machine_acct)
    checks["token"] = {"status": t_status, "detail": t_detail}

    return _finish("create" if create else "check", checks)


def _handle_fields(proj, create=False, tok=None, fresh=False, created=False):
    """Check or create/update the Project's `Status` (SINGLE_SELECT) and `Host` (TEXT) fields."""
    nodes = [n for n in ((proj.get("fields") or {}).get("nodes") or []) if isinstance(n, dict) and n.get("name")]
    by_name = {str(n["name"]).lower(): n for n in nodes}
    field_ids = [n["id"] for n in nodes if n.get("id") and str(n.get("name") or "").lower() == "title"]

    status_f = by_name.get("status")
    host_f = by_name.get("host")
    made = []
    owed = []
    kept_note = ""

    opts_input = [{"name": n, "color": c, "description": d} for n, _hex, c, d in STATUS_OPTIONS]
    if status_f is not None:
        dtype = str(status_f.get("dataType") or ("SINGLE_SELECT" if "options" in status_f else ""))
        if dtype and dtype != "SINGLE_SELECT":
            return {"status": "FAIL", "detail": "Status field has dataType %s, expected SINGLE_SELECT" % dtype}, field_ids
        have_opts = {str(o.get("name") or "").lower() for o in (status_f.get("options") or []) if isinstance(o, dict)}
        miss_opts = [n for n in STATUS_OPTION_NAMES if n.lower() not in have_opts]
        if miss_opts:
            # updateProjectV2Field replaces the whole option set and sends no option ids, so every item's
            # Status would be lost: rewrite only on a Project with no items (or one this run created)
            if create and fresh:
                send = list(opts_input)
                kept = []
                if not created:
                    # An item-less Project this run did not create keeps every option the owner added: the
                    # rewrite sends them back by name, colour and description (no item holds a value to lose).
                    # GitHub's own defaults (Todo) look the same after a run that broke before its rewrite, so
                    # the detail names every kept option and the owner deletes what is unwanted (D1-A, never
                    # dropped by name: an owner's own "Todo" would go too).
                    ours = {n.lower() for n in STATUS_OPTION_NAMES}
                    for o in status_f.get("options") or []:
                        if isinstance(o, dict) and str(o.get("name") or "").lower() not in ours and o.get("name"):
                            send.append({"name": o["name"], "color": o.get("color") or "GRAY",
                                         "description": o.get("description") or ""})
                            kept.append(str(o["name"]))
                ust, udata = graphql(UPDATE_FIELD_MUTATION, {
                    "input": {
                        "fieldId": status_f["id"],
                        "name": "Status",
                        "singleSelectOptions": send,
                    }
                }, tok=tok)
                errs = gql_errors(udata) if ust == 200 else [{"message": "HTTP %s" % (ust or 0)}]
                if errs:
                    return {"status": "FAIL", "detail": "updateProjectV2Field(Status) failed (%s)" % errs[0].get("message")}, field_ids
                made.append("Status options (%s)" % ", ".join(STATUS_OPTION_NAMES))
                if kept:
                    kept_note = "kept: %s — delete %s in the Project if unwanted" % (
                        ", ".join(kept), "it" if len(kept) == 1 else "them")
            elif create:
                owed.append("Status missing options: %s (add them in the Project's UI; on a Project with"
                            " items this run sends no option ids, which would clear every item's Status)" % ", ".join(miss_opts))
            else:
                owed.append("Status missing options: %s" % ", ".join(miss_opts))
        if status_f.get("id"):
            field_ids.append(status_f["id"])
    else:
        if create:
            cst, cdata = graphql(CREATE_FIELD_MUTATION, {
                "input": {
                    "projectId": proj["id"],
                    "dataType": "SINGLE_SELECT",
                    "name": "Status",
                    "singleSelectOptions": opts_input,
                }
            }, tok=tok)
            errs = gql_errors(cdata) if cst == 200 else [{"message": "HTTP %s" % (cst or 0)}]
            fnode = (((cdata or {}).get("data") or {}).get("createProjectV2Field") or {}).get("projectV2Field") if isinstance((cdata or {}).get("data"), dict) else None
            if errs or not isinstance(fnode, dict) or not fnode.get("id"):
                return {"status": "FAIL", "detail": "createProjectV2Field(Status) failed (%s)" % (errs[0].get("message") if errs else "no field")}, field_ids
            field_ids.append(fnode["id"])
            made.append("Status (%s)" % ", ".join(STATUS_OPTION_NAMES))
        else:
            owed.append("Status")

    if host_f is not None:
        dtype = str(host_f.get("dataType") or "TEXT")
        if dtype != "TEXT":
            return {"status": "FAIL", "detail": "Host field has dataType %s, expected TEXT" % dtype}, field_ids
        if host_f.get("id"):
            field_ids.append(host_f["id"])
    else:
        if create:
            cst, cdata = graphql(CREATE_FIELD_MUTATION, {
                "input": {
                    "projectId": proj["id"],
                    "dataType": "TEXT",
                    "name": "Host",
                }
            }, tok=tok)
            errs = gql_errors(cdata) if cst == 200 else [{"message": "HTTP %s" % (cst or 0)}]
            fnode = (((cdata or {}).get("data") or {}).get("createProjectV2Field") or {}).get("projectV2Field") if isinstance((cdata or {}).get("data"), dict) else None
            if errs or not isinstance(fnode, dict) or not fnode.get("id"):
                return {"status": "FAIL", "detail": "createProjectV2Field(Host) failed (%s)" % (errs[0].get("message") if errs else "no field")}, field_ids
            field_ids.append(fnode["id"])
            made.append("Host (TEXT)")
        else:
            owed.append("Host")

    if owed:
        return {"status": "owed", "detail": "; ".join(owed)}, field_ids
    if made:
        return {"status": "made", "detail": "configured " + ", ".join(made)
                + ("; " + kept_note if kept_note else "")}, field_ids
    return {"status": "ok", "detail": "Status (%s), Host (TEXT)" % ", ".join(STATUS_OPTION_NAMES)}, field_ids


def _view_has_label(view, label):
    filt = view.get("filter")
    pos, neg = parse_label_filter(filt)
    return filter_allows_issues(filt) and not filter_has_no_label(filt) and pos == {label} and label not in neg


def _handle_views(proj, visible_field_ids, create=False, tok=None, fresh=False, created=False):
    """Check or configure Ships and Steps with their respective label filters; fail on job views."""
    nodes = [n for n in ((proj.get("views") or {}).get("nodes") or []) if isinstance(n, dict)]
    required = {
        name: next((v for v in nodes
                    if str(v.get("name") or "").strip().lower() == name.lower()
                    and str(v.get("layout") or "") == layout), None)
        for name, layout in REQUIRED_VIEWS
    }
    # GitHub gives a new Project one unfiltered default view. On a Project with no items, --create turns that
    # view into Steps, but only when it is the one unfiltered extra view: any other view is the owner's, never
    # renamed. On a Project this run created the lone extra view is GitHub's whatever its name or layout (no
    # live record of the default's shape was read); on an item-less Project it did not create, the owner may
    # have made it, so only a table named "View <n>" is taken. Job exclusion runs over every other view first.
    spare = None
    if create and fresh and required.get("Steps") is None:
        extras = [v for v in nodes if not any(v is h for h in required.values())
                  and not str(v.get("filter") or "").strip()]
        if len(extras) == 1 and extras[0].get("id") and (
                created or (str(extras[0].get("layout") or "") == "TABLE_LAYOUT"
                            and re.match(r"^View \d+$", str(extras[0].get("name") or "").strip()))):
            spare = extras[0]
    for v in nodes:
        # A required view is rewritten to label:<kind> below in --create, whatever its filter; in --check an
        # unfiltered one is owed. Every extra view that would show a job fails job exclusion.
        if v is spare:
            continue
        if any(v is hit for hit in required.values()) and (create or not str(v.get("filter") or "").strip()):
            continue
        if view_targets_job(v):
            return {"status": "FAIL", "detail": "view %r targets job (D1-A: job is a label with no view); set its"
                    " filter or delete it in the Project" % (v.get("name") or v.get("filter"))}

    repurposed = []
    if spare is not None:
        spare_name = spare.get("name")
        uinp = {"viewId": spare["id"], "name": "Steps", "layout": "TABLE_LAYOUT", "filter": "label:step"}
        if visible_field_ids:
            uinp["configuration"] = {"visibleFieldIds": visible_field_ids}
        ust, udata = graphql(UPDATE_VIEW_MUTATION, {"input": uinp}, tok=tok)
        errs = gql_errors(udata) if ust == 200 else [{"message": "HTTP %s" % (ust or 0)}]
        vnode = (((udata or {}).get("data") or {}).get("updateProjectV2View") or {}).get("projectV2View") if isinstance((udata or {}).get("data"), dict) else None
        if errs or not isinstance(vnode, dict) or not _view_has_label(vnode, "step"):
            return {"status": "FAIL", "detail": "updateProjectV2View(%s → Steps) failed (%s)" %
                    (spare_name, errs[0].get("message") if errs else "view not configured")}
        required["Steps"] = vnode
        repurposed.append("Steps (TABLE_LAYOUT, label:step, from %r)" % spare_name)

    made = list(repurposed)
    owed = []
    for req_name, req_layout in REQUIRED_VIEWS:
        label = "ship" if req_name == "Ships" else "step"
        req_filter = "label:" + label
        configured = False
        hit = required[req_name]
        if hit is None and create:
            inp = {"projectId": proj["id"], "name": req_name, "layout": req_layout}
            if visible_field_ids:
                inp["configuration"] = {"visibleFieldIds": visible_field_ids}
            cst, cdata = graphql(CREATE_VIEW_MUTATION, {"input": inp}, tok=tok)
            errs = gql_errors(cdata) if cst == 200 else [{"message": "HTTP %s" % (cst or 0)}]
            vnode = (((cdata or {}).get("data") or {}).get("createProjectV2View") or {}).get("projectV2View") if isinstance((cdata or {}).get("data"), dict) else None
            if errs or not isinstance(vnode, dict) or not vnode.get("id"):
                return {"status": "FAIL", "detail": "createProjectV2View(%s) failed (%s)" % (req_name, errs[0].get("message") if errs else "no view")}
            hit = vnode
            configured = True
        if hit is None:
            owed.append("%s (%s, %s)" % (req_name, req_layout, req_filter))
            continue
        if not _view_has_label(hit, label):
            if not create:
                owed.append("%s filter must select issues with %s" % (req_name, req_filter))
                continue
            ust, udata = graphql(UPDATE_VIEW_MUTATION,
                                 {"input": {"viewId": hit["id"], "filter": req_filter}}, tok=tok)
            errs = gql_errors(udata) if ust == 200 else [{"message": "HTTP %s" % (ust or 0)}]
            vnode = (((udata or {}).get("data") or {}).get("updateProjectV2View") or {}).get("projectV2View") if isinstance((udata or {}).get("data"), dict) else None
            if errs or not isinstance(vnode, dict) or not _view_has_label(vnode, label):
                return {"status": "FAIL", "detail": "updateProjectV2View(%s) failed (%s)" %
                        (req_name, errs[0].get("message") if errs else "filter not configured")}
            configured = True
        if configured:
            made.append("%s (%s, %s)" % (req_name, req_layout, req_filter))

    if owed:
        return {"status": "owed", "detail": "configuration owed: " + ", ".join(owed)}
    if made:
        return {"status": "made", "detail": "configured " + ", ".join(made)}
    return {"status": "ok", "detail": "Ships (BOARD_LAYOUT, label:ship), Steps (TABLE_LAYOUT, label:step)"}


def _handle_collaborator(proj, machine_acct, can_update, create=False, tok=None, fresh=False):
    """Check or grant the machine account `WRITER` role on the Project.
    can_update is the machine token's own viewerCanUpdate (True for WRITER or ADMIN), or None when unread."""
    if not machine_acct:
        return {"status": "owed", "detail": "no machine_account in repos.json"}
    if can_update is True:
        return {"status": "ok", "detail": "%s can update the Project (WRITER or ADMIN)" % machine_acct}
    unread = can_update is None
    if unread and not (create and fresh):
        # An unread role may be ADMIN: a grant could lower it, so only a Project this run created takes one.
        return {"status": "owed", "detail": "%s: its access is unverified (the machine token could not read the"
                " Project; see token); check its role in Project settings" % machine_acct}
    if not create:
        return {"status": "owed", "detail": "%s needs WRITER on the Project (it cannot update it)" % machine_acct}

    ust, udata = graphql(USER_QUERY, {"login": machine_acct}, tok=tok)
    uerrs = gql_errors(udata) if ust == 200 else [{"message": "HTTP %s" % (ust or 0)}]
    unode = ((udata or {}).get("data") or {}).get("user") if isinstance((udata or {}).get("data"), dict) else None
    if uerrs or not isinstance(unode, dict) or not unode.get("id"):
        return {"status": "FAIL", "detail": "cannot resolve user %s (%s)" % (machine_acct, uerrs[0].get("message") if uerrs else "not found")}

    mst, mdata = graphql(UPDATE_COLLAB_MUTATION, {"projectId": proj["id"], "userId": unode["id"]}, tok=tok)
    merrs = gql_errors(mdata) if mst == 200 else [{"message": "HTTP %s" % (mst or 0)}]
    if merrs:
        return {"status": "FAIL", "detail": "updateProjectV2Collaborators(%s) failed (%s)" % (machine_acct, merrs[0].get("message"))}
    return {"status": "made", "detail": "%s granted WRITER%s" % (machine_acct, " (its role was unreadable before)" if unread else "")}


def _keys_check(key_problems, key_owed, key_made, key_ok):
    """The keys line: any problem is FAIL, then owed, then made, then ok."""
    if key_problems:
        return {"status": "FAIL", "detail": "; ".join(key_problems)}
    if key_owed:
        return {"status": "owed", "detail": "missing: " + ", ".join(key_owed)}
    if key_made:
        return {"status": "made", "detail": ", ".join(key_made + key_ok)}
    return {"status": "ok", "detail": ", ".join(key_ok)}


def _finish(mode, checks):
    counts = {"ok": 0, "made": 0, "owed": 0, "FAIL": 0}
    for k in CHECK_ORDER:
        if k in checks:
            st = checks[k].get("status") or "FAIL"
            counts[st] = counts.get(st, 0) + 1
    if counts["FAIL"]:
        overall = "FAIL"
        ok = False
    elif mode == "create":
        # In --create, the machine token's `project` scope may still be owed by the owner (S4's
        # prerequisite); any other owed item means --create did not finish setting up the home.
        non_token_owed = [k for k, v in checks.items() if k != "token" and v.get("status") == "owed"]
        if non_token_owed:
            overall = "owed"
            ok = False
        else:
            overall = "made" if counts["made"] else "ok"
            ok = True
    else:
        if counts["owed"]:
            overall = "owed"
            ok = False
        else:
            overall = "ok"
            ok = True
    return {
        "mode": mode,
        "ok": ok,
        "status": overall,
        "counts": counts,
        "checks": checks,
    }


def render_text(res):
    lines = ["helm issues setup (%s):" % res["mode"]]
    checks = res.get("checks") or {}
    for k in CHECK_ORDER:
        if k not in checks:
            continue
        c = checks[k]
        lines.append("  %-4s  %-13s  %s" % (c.get("status"), k, c.get("detail") or ""))
    c = res.get("counts") or {}
    parts = ["%d %s" % (c[w], w) for w in ("ok", "made", "owed", "FAIL") if c.get(w)]
    lines.append("helm issues setup: %s (%s)" % (res.get("status"), ", ".join(parts) or "none"))
    return "\n".join(lines)


def run_setup(create=False, as_json=False):
    if create:
        mark = unattended()
        if mark:
            msg = "helm issues setup --create: refused in an unattended session (%s) — run under the owner's login" % mark
            if as_json:
                print(json.dumps({"mode": "create", "ok": False, "status": "FAIL", "error": msg}, sort_keys=True))
            else:
                print(msg, file=sys.stderr)
            return 2
    res = evaluate(create=create)
    if as_json:
        print(json.dumps(res, indent=2, sort_keys=True))
    else:
        print(render_text(res))
    return 0 if res.get("ok") else 1
