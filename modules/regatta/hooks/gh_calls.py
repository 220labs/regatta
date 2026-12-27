"""Small, local GitHub reply counts. Only fixed route words reach disk; Python 3.9, stdlib."""
import os
import re
import sqlite3
import stat
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

KEEP = 48 * 3600
AHEAD = 3600 + 300  # a window is an hour; a host's clock may run a little behind GitHub's
_LOCK = threading.Lock()
# Unknown routes lose their whole tail. In particular a ref, branch or content path may contain slashes
# and endpoint words: never decide which pieces are private by their spelling alone.
REPO_ROUTES = (
    "", "pulls", "pulls/{id}", "pulls/{id}/commits", "pulls/{id}/files", "pulls/{id}/merge",
    "pulls/{id}/comments", "pulls/{id}/reviews", "pulls/{id}/reviews/{id}",
    "pulls/{id}/reviews/{id}/comments", "pulls/comments/{id}",
    "issues", "issues/{id}", "issues/{id}/comments", "issues/comments/{id}",
    "issues/{id}/events", "issues/{id}/labels", "issues/{id}/labels/{name}", "issues/{id}/assignees",
    "labels", "labels/{name}", "collaborators/{user}", "collaborators/{user}/permission", "invitations",
    "actions/runs", "actions/runs/{id}", "actions/runs/{id}/jobs", "actions/runs/{id}/logs",
    "actions/runs/{id}/rerun", "actions/runs/{id}/rerun-failed-jobs",
    "actions/runs/{id}/attempts/{id}", "actions/runs/{id}/attempts/{id}/jobs",
    "actions/jobs/{id}", "actions/jobs/{id}/logs", "actions/workflows", "actions/workflows/{workflow}",
    "actions/workflows/{workflow}/runs", "actions/runners", "actions/runners/{id}",
    "commits", "commits/{ref}/check-runs", "commits/{ref}/status", "commits/{ref}/statuses",
    "commits/{ref}/pulls", "commits/{ref}/comments", "commits/{ref}", "statuses/{ref}",
    "branches", "branches/{branch}/protection/required_status_checks",
    "branches/{branch}/protection", "branches/{branch}",
    "git/ref/{ref}", "git/refs/{ref}", "git/matching-refs/{ref}",
    "git/commits/{sha}", "git/trees/{sha}", "git/blobs/{sha}", "git/tags/{sha}",
    "contents/{path}", "compare/{ref}", "releases", "releases/latest", "releases/tags/{tag}",
    "releases/{id}", "check-runs/{id}", "check-runs/{id}/annotations", "rulesets", "rulesets/{id}", "activity", "events", "tags",
)
OTHER_ROUTES = ("graphql", "user", "user/repos", "user/repository_invitations", "users/{user}", "users/{user}/repos",
                "orgs/{org}/repos", "search/issues", "search/repositories", "rate_limit",
                "installation/repositories")
VERBS = frozenset("check list show get set add remove run watch wait poll sweep tick tend status scan "
                  "probe open close create update sync health read write report serve sample ingest "
                  "publish dispatch finish push pull merge enqueue claim collect prune drain render verify "
                  "restack stuck ready hold ask-ci rerun rerun-red carry carried prepare "
                  "round tug board seeds orphans adopt act".split())


def _patterns(routes):
    for route in routes:
        pattern = re.escape(route)
        for field in re.findall(r"\{([a-z]+)\}", route):
            part = r"[0-9]+" if field == "id" else r"[0-9a-fA-F]{7,64}" if field == "sha" else (
                r".+" if field in ("ref", "branch", "path", "tag") else r"[^/]+")
            pattern = pattern.replace(re.escape("{" + field + "}"), part)
        yield re.compile(pattern), route


_REPO = tuple(_patterns(REPO_ROUTES))
_OTHER = tuple(_patterns(OTHER_ROUTES))


def route(path):
    path = urlsplit(path).path.strip("/")  # no query or fragment, including on a full URL
    # a renamed repository's redirect names it by id
    repo = re.fullmatch(r"(?:repos/[^/]+/[^/]+|repositories/[0-9]+)(?:/(.*))?", path)
    tail = (repo[1] or "") if repo else path
    prefix = "/repos/{owner}/{repo}" if repo else ""
    for pattern, template in _REPO if repo else _OTHER:
        if pattern.fullmatch(tail):
            return prefix + ("/" + template if template else "")
    return prefix + "/{path}"


def program(argv):
    base = os.path.basename(argv[0]) if argv else ""
    base = base if re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", base) else "{program}"
    return base + (" " + argv[1] if len(argv) > 1 and argv[1] in VERBS else "")


def _file(directory):
    return Path(directory) / "calls.sqlite3"


def _own(f):
    """The record file's identity, made if missing; None where it is not this user's plain private file.
    Never opens an existing one: closing any descriptor of a file drops every lock this process holds on
    it (POSIX), a SQLite write lock in another thread included."""
    try:
        os.close(os.open(f, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600))
    except FileExistsError:
        pass
    st = os.lstat(f)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or stat.S_IMODE(st.st_mode) & 0o077:
        return None
    return st.st_dev, st.st_ino, st.st_ctime_ns  # a freed inode number is given out again at once


def record(directory, status, path, headers, limited=False, wait=0.02):
    """One reply, no network call; at most `wait` seconds for each lock, and no disk sync. Failures lose
    only the count; a record SQLite calls damaged is removed, so the next reply starts a new one."""
    if not _LOCK.acquire(timeout=wait):
        return
    db = f = own = None
    damaged = False
    try:
        h = {k.lower(): v for k, v in headers.items()}
        reset, used = int(h["x-ratelimit-reset"]), int(h["x-ratelimit-used"])
        resource = h["x-ratelimit-resource"]
        now = time.time()
        if not now - KEEP < reset <= now + AHEAD or used < 0 or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", resource):
            return
        free = status == 304 or (h.get("x-ratelimit-remaining") == "0" and (status == 429 or limited))
        row = (reset, resource, program(sys.argv), route(path), int(not free), int(free), used, time.time_ns())
        folder = Path(directory)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if folder.is_symlink() or stat.S_IMODE(folder.stat().st_mode) & 0o077:
            return
        f = _file(folder)
        own = _own(f)
        if own is None:
            return
        db = sqlite3.connect(str(f), timeout=wait)
        db.execute("PRAGMA synchronous=OFF")  # a busy disk must not hold the caller; a torn file is replaced
        db.execute("PRAGMA max_page_count=512")  # about 2 MiB; expired rows' pages are reused
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS calls (reset INTEGER, resource TEXT, program TEXT, path TEXT, "
                   "counted INTEGER, free INTEGER, used INTEGER, observed INTEGER, "
                   "PRIMARY KEY (reset, resource, program, path))")
        db.execute("DELETE FROM calls WHERE reset <= ?", (now - KEEP,))
        db.execute("INSERT INTO calls VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                   "ON CONFLICT (reset, resource, program, path) DO UPDATE SET "
                   "counted=counted+excluded.counted, free=free+excluded.free, "
                   "used=CASE WHEN excluded.observed >= observed THEN excluded.used ELSE used END, "
                   "observed=MAX(observed, excluded.observed)", row)
        db.commit()
    except Exception as e:  # noqa: BLE001  # cq: broad-except optional telemetry must never change the caller's result
        # busy and full are OperationalError, and leave the record alone
        damaged = type(e) is sqlite3.DatabaseError and any(w in str(e) for w in ("malformed", "not a database"))
    finally:
        try:
            if db is not None:
                db.close()
            if damaged and _own(f) == own:  # not one another process has replaced already
                for old in (str(f) + "-journal", str(f)):
                    if os.path.lexists(old):
                        os.remove(old)
        except (OSError, sqlite3.Error):
            pass
        finally:
            _LOCK.release()


def read(directory, reset=None):
    """Every kept row, or one window's. No creation, pruning or other writes. A missing record reads
    empty; one that cannot be read (locked past two seconds, damaged) raises OSError or sqlite3.Error."""
    f = _file(directory)
    if not os.path.lexists(f):
        return []
    db = sqlite3.connect(f.absolute().as_uri() + "?mode=ro", uri=True, timeout=2)
    try:
        now = time.time()
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='calls'").fetchone():
            return []  # made, its first reply not yet written
        rows = db.execute("SELECT reset, resource, program, path, counted, free, used, observed FROM calls "
                          "WHERE reset > ? AND reset <= ?", (now - KEEP, now + AHEAD)).fetchall()
        return [r for r in rows if reset is None or r[0] == reset]
    finally:
        db.close()
