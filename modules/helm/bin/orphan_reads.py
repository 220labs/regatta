"""Held orphans, the readers (held-orphans-steps S1): one for each name in orphanlib.INPUTS, and the sweep over the
repos cloned here. Every reader returns its value or raises; none returns less than it was asked for, because a
candidate is judged by what is *not* there (no live entry), so a row dropped here would make one up.

What a raise says is printed for a confidential or guarded repo too, so no message here names a repo, a scope, a branch
or an address. The sweep writes nothing: git's config, the registry, `dispatch-queue list` and GitHub's pulls are read.
Not seen from here: an entry in another host's node-local store (a confidential scope that names no shared queue, a
spawn's), and an open repo's spawn in a scope's queue with no store here, which the report counts.
"""
import contextlib
import datetime
import json
import os
import re
import subprocess
import time

import adoptlib
import helmlib
import orphanlib

PAGE = 100        # GitHub's largest page
PAGES = 100       # a list still full at this page is cut, not whole
API_S = 15
QUEUE_S = 90
DEADLINE = 300    # one pass by hand, every repo cloned here
WORD = re.compile(r"[a-z][a-z-]{0,30}")   # a queue word shown as it is
REPO_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")   # a hook's caller sets them, and they win over `git -C`
STAMPS = ("event_at", "done_at", "ended_at", "put_at", "queued_at")


def _raise(why):
    raise adoptlib.Unread(why)


def _left(deadline, cap):
    left = deadline - time.time()
    return min(cap, left) if left >= 1 else _raise("no time left to read it")


def _origin(repo, deadline):
    """The address REPO's checkout is configured with, "" with none: never `remote get-url`, which applies a login's
    rewrites, tokens included."""
    r = subprocess.run(["git", "-C", str(helmlib._common().PROJECTS / repo), "config", "--get", "remote.origin.url"],
                       capture_output=True, text=True, timeout=_left(deadline, 10), stdin=subprocess.DEVNULL,
                       env={k: v for k, v in os.environ.items() if k not in REPO_VARS})
    return r.stdout.strip() if r.returncode == 0 else ""


def _text(d, key):
    v = d.get(key) if isinstance(d, dict) else None
    return v if isinstance(v, str) and v else None


class Readers:
    """One pass's readers. The registry and the queue are read once a pass, and a read that failed stays failed for it:
    every repo of the pass is judged on the same two."""

    def __init__(self):
        self._kept = {}

    def inputs(self):
        return {"guard": self.guard, "queue": self.queue, "prs": self.prs}

    def _once(self, name, fn, *args):
        if name not in self._kept:
            try:
                self._kept[name] = (fn(*args), None)
            except adoptlib.Unread as e:
                self._kept[name] = (None, str(e))
            except Exception as e:   # noqa: BLE001  # cq: broad-except kept as orphanlib.read says it, never read twice
                self._kept[name] = (None, type(e).__name__)
        value, why = self._kept[name]
        return value if why is None else _raise(why)

    # ---- guard

    def registry(self):
        return self._once("registry", self._registry)

    @staticmethod
    def _registry():
        reg, torn = helmlib._common().read_registry()
        if torn or reg is None:
            _raise("the registry does not read")
        if helmlib.guard_unread():
            _raise("the guarded list does not read (keel's gate, regatta/guarded or the confidential roots)")
        return reg

    def guard(self, repo, deadline):
        """Whose text REPO's is. REPO None: the registry and the guarded list alone, before any repo is listed (R18)."""
        self.registry()   # raises where either list does not read
        if repo is None:
            return orphanlib.Guard(None)
        keys = self._keys(repo)
        if any(self._confidential(k) for k in keys):
            return orphanlib.Guard("confidential")
        projects = helmlib._common().PROJECTS
        return orphanlib.Guard("guarded" if any(helmlib.guarded(str(projects / k)) for k in keys) else None)

    def _keys(self, repo):
        """REPO and every other registry key of its GitHub repository: one closed key closes them all, as the core's
        open_slugs has it."""
        rows = self.registry().get("repos") or {}
        slug = (_text(rows.get(repo), "github") or "").lower()
        return [repo] + [k for k, row in rows.items() if slug and (_text(row, "github") or "").lower() == slug]

    def _confidential(self, repo):
        """The names of the confidential scopes that list REPO."""
        reg, common = self.registry(), helmlib._common()
        return set(adoptlib.scopes_of(repo, reg, common)) & set(common.confidential_scopes(reg=reg))

    def unreached(self):
        """The confidential scopes whose shared queue is named and has no store here, by dispatch-queue's own rule: its
        listing leaves them out, unsaid. An open repo's entry may sit there too (a spawn), which no read here can tell."""
        return self._once("scopes", self._unreached)

    def _unreached(self):
        reg, common = self.registry(), helmlib._common()
        named = [n for n, sc in common.confidential_scopes(reg=reg).items() if sc.get("queue_repo") is not None]
        if not named:
            return frozenset()
        exe = helmlib.peer("dispatch-queue") or _raise("dispatch-queue is not installed here (wharf-runs)")
        stores = common.load_source("dispatch_queue_for_orphans", str(exe)).scope_stores(reg)
        return frozenset(n for n in named if (stores.get(n) or (None,))[0] is None)

    # ---- queue

    def queue(self, repo, deadline):
        """REPO's entries, finished ones too, in every store this host reads."""
        if self._confidential(repo) & self.unreached():
            _raise("its scope's shared queue is not reached from here")
        entries = self._once("queue", self._queue, deadline)
        path, mine = str(helmlib._common().PROJECTS / repo), {}
        for word, _ in entries:
            if word not in mine:
                mine[word] = adoptlib.same_repo(path, word)
        return tuple(e for word, e in entries if mine[word])

    @staticmethod
    def _queue(deadline):
        """[(repo path, Entry)] of `dispatch-queue list --all --json`; adoptlib.read_queue drops an entry with no repo or
        branch, which here could be the live one, and the listing of a host with no queue home is empty, not unread."""
        lines, why = helmlib._common().config_read("wharf-runs/queue-repo")
        if why or not lines or lines[0].strip().lower() in ("", "off"):
            _raise("this host reads no fleet queue (wharf-runs/queue-repo)")
        r = adoptlib._queue(["list", "--all", "--json"], deadline, QUEUE_S)
        if r.returncode:
            _raise("dispatch-queue list: exit %d" % r.returncode)
        d = json.loads(r.stdout)
        if not isinstance(d, dict) or d.get("unreadable") is not False or not isinstance(d.get("entries"), list):
            why = d.get("why") if isinstance(d, dict) else None   # each names its store, a scope's too: counted, not quoted
            _raise("the queue does not read whole (%d store(s) said why)" % (len(why) if isinstance(why, list) else 0))
        return [(_path(e), _entry(e)) for e in d["entries"]]

    # ---- prs

    def prs(self, repo, deadline):
        """Every open PR of REPO's origin, ready ones too."""
        common = helmlib._common()
        slug, row = common.repo_slug(_origin(repo, deadline)), self.registry()["repos"].get(repo)
        if not slug:
            _raise("its origin's address does not read as a GitHub one")
        if slug.lower() != (_text(row, "github") or "").lower():
            # a re-pointed clone: its PRs would be judged by this key's entries, and shown under this key's guard
            _raise("its origin is not the repository the registry names")
        got = self._pulls(common, slug, deadline)
        if len(got) >= PAGE and {p.number for p in self._pulls(common, slug, deadline)} != {p.number for p in got}:
            # a PR closed between two pages moves the next one back a page, past the read; a full first page alone is
            # such a list too, its second page emptied by the close
            _raise("the list of open PRs changed while its pages were read")
        return got

    @staticmethod
    def _pulls(common, slug, deadline):
        out = []
        for page in range(1, PAGES + 1):
            st, rows = common.api("GET", "/repos/%s/pulls?state=open&sort=created&direction=asc&per_page=%d&page=%d" % (
                slug, PAGE, page), timeout=_left(deadline, API_S))
            if st != 200 or not isinstance(rows, list):
                _raise("the open PRs do not read (HTTP %s)" % (st or "none"))
            out += [_pr(x) for x in rows]
            if len(rows) < PAGE:
                return tuple(out)
        _raise("the list of open PRs is cut at page %d" % PAGES)


def _path(e):
    word = _text(e, "repo") or _raise("a queue entry names no repo")
    return word if word.startswith("/") else str(helmlib._common().PROJECTS / word)


def _entry(e):
    branch = _text(e, "branch") or _raise("a queue entry names no branch")
    state = _text(e, "state")
    if not state or not WORD.fullmatch(state):
        _raise("a queue entry has no state")
    said = _text(e.get("proof"), "road") or _text(e, "outcome") or ""
    return orphanlib.Entry(branch, state, said if WORD.fullmatch(said) else "",
                           max(adoptlib.num(e.get(k), 0) for k in STAMPS))


def _pr(x):
    head = x.get("head") if isinstance(x, dict) else None
    branch, sha = _text(head, "ref"), _text(head, "sha")
    if not branch or not sha:
        _raise("an open PR came with no head")
    labels = x.get("labels")
    if not isinstance(labels, list) or not all(_text(n, "name") for n in labels):
        _raise("an open PR came with no labels")
    if not isinstance(x.get("number"), int):
        _raise("an open PR came with no number")
    try:
        opened = datetime.datetime.fromisoformat((_text(x, "created_at") or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        _raise("an open PR came with no opening time")
    return orphanlib.PR(x["number"], branch, sha, tuple(n["name"] for n in labels), opened)


def _here(repo):
    """True when REPO is cloned here, or cannot be looked at: its own read then says so."""
    try:
        os.stat(helmlib._common().PROJECTS / repo / ".git")
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True
    return True


def repos(reg):
    """([registry key], skipped): the registry's repos cloned here, from the one read the guard made; SKIPPED counts
    those it gives no GitHub address. A row that is torn is no such word: the repo stays, and its `prs` refuses it."""
    here = {name: not isinstance(row, dict) or bool(row.get("github"))
            for name, row in (reg.get("repos") or {}).items() if _here(name)}
    return [name for name, listed in here.items() if listed], sum(not listed for listed in here.values())


def sweep(deadline=None):
    """(results, skipped, unreached): orphanlib.gather's answer for each repo cloned here, and how many confidential
    scopes' named queues have no store here. Raises orphanlib.Unread where the guard does not read: no repo is listed
    then (R18)."""
    deadline = deadline or time.time() + DEADLINE
    readers = Readers()
    reads, known = readers.inputs(), {}
    orphanlib.read("guard", reads, None, deadline)
    names, skipped = repos(readers.registry())
    for name in names:
        # each guard before the first network read: a repo the deadline cuts off is still named, or fenced
        with contextlib.suppress(orphanlib.Unread):   # gather reads it again, and says why
            known[name] = {"guard": orphanlib.read("guard", reads, name, deadline)}
    results = [orphanlib.gather(name, reads, deadline, known.get(name)) for name in names]
    try:
        unreached = len(readers.unreached())
    except adoptlib.Unread:
        unreached = 0   # the queue is unread for every repo a scope could hide, or no repo was read at all
    return results, skipped, unreached
