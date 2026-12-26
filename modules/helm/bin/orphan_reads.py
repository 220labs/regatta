"""Held orphans, the readers (held-orphans-steps S1, S3, S6–S8): one for each name in orphanlib.INPUTS, the sweep over
the repos cloned here, and `overlap`, a hint on a finished row that is no input. Every reader returns its value or raises;
none returns less than it was asked for, because a candidate is judged by what is *not* there (no live entry), so a row
dropped here would make one up.

What a raise says is printed for a confidential or guarded repo too, so no message here names a repo, a scope, a branch
or an address. The sweep writes nothing: git's config, the registry, `dispatch-queue list`, GitHub's pulls and the ask
poll's bare mirror are read. The mirror is the poll's to refresh; nothing here fetches. Whether an item of a doc waits for
the owner is keel's word, by the doc's text and its history there.
Not seen from here: an entry in another host's node-local store (a confidential scope that names no shared queue, a
spawn's), and an open repo's spawn in a scope's queue with no store here, which the report counts.
"""
import contextlib
import json
import os
import re
import subprocess
import sys
import time

import adoptlib
import helmlib
import orphanlib

PAGE = 100        # GitHub's largest page
PAGES = 100       # a list still full at this page is cut, not whole
API_S = 15
QUEUE_S = 90
GIT_S = 30
DEADLINE = 300    # one pass by hand, every repo cloned here
SPENT_S = 1       # with less than this left no reader starts (`_left`)
WORD = re.compile(r"[a-z][a-z-]{0,30}")   # a queue word shown as it is
# a hook's caller sets them, and they win over `git -C`, over its objects and over its config
REPO_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_CONFIG")
CALLER_VARS = REPO_VARS + ("GIT_CONFIG_PARAMETERS",)   # the last is a caller's `git -c`, which wins over PINS
# a doc may be named `:a.md`, and a replace ref shows another commit under a sha
READ_VARS = {"GIT_NO_LAZY_FETCH": "1", "GIT_LITERAL_PATHSPECS": "1", "GIT_NO_REPLACE_OBJECTS": "1"}
# a login's own values would drop the commits after a doc's move, put a signature's check among the rows, print a message in
# another encoding, quote a path, miss a move among many files, or refuse the mirror to keel's git, which names no --git-dir
PINS = {"log.follow": "false", "log.showSignature": "false", "i18n.logOutputEncoding": "UTF-8",
        "core.quotePath": "false", "diff.renameLimit": "0", "safe.bareRepository": "all"}
PARTIAL = re.compile(r"remote\..*\.(promisor|partialclonefilter)|extensions\.partialclone")   # helmlib.mirror_partial's
# files every branch writes in, whose shared lines say nothing of whose work a line is
LISTS = re.compile(r"docs/handoff/|TODO\.md$|\.helloworld/allowlist\.txt$|(?:.*/)?CHANGELOG\.md$", re.S)
STAMPS = ("event_at", "done_at", "ended_at", "put_at", "queued_at")


class _Shared(adoptlib.Unread):
    """A read the pass makes once for every repo (Readers._once) did not answer."""
    shared = True


class _Unasked(adoptlib.Unread):
    """Refused before the read every repo shares was asked for."""
    asked = False


def _raise(why):
    raise adoptlib.Unread(why)


def _left(deadline, cap):
    left = deadline - time.time()
    return min(cap, left) if left >= SPENT_S else _raise("no time left to read it")


@contextlib.contextmanager
def _mirror_env():
    """This process's environment as a read of the mirror needs it, for keel's own git too: no caller's repository, and
    no blob fetched from origin (git 2.44 and later; the `mirror` reader refuses a partial one, whatever git it is), and
    PINS over any login's config and the caller's."""
    n = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
    pins = {"GIT_CONFIG_COUNT": str(n + len(PINS))}
    for k, (key, value) in enumerate(PINS.items(), n):
        pins.update({"GIT_CONFIG_KEY_%d" % k: key, "GIT_CONFIG_VALUE_%d" % k: value})
    kept = {k: os.environ.get(k) for k in CALLER_VARS + tuple(READ_VARS) + tuple(pins)}
    for k in CALLER_VARS:
        os.environ.pop(k, None)
    os.environ.update(READ_VARS, **pins)
    try:
        yield
    finally:
        for k, v in kept.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def _mirror(repo):
    return helmlib.ask_mirror(helmlib._common().PROJECTS / repo)


def _git(repo, deadline, *args, ok=(0,), said=b""):
    """(exit, stdout as bytes) of a read-only git in REPO's mirror, with SAID on its stdin. Raises for an exit not in OK."""
    with _mirror_env():
        r = subprocess.run(["git", "-C", str(_mirror(repo)), "--git-dir", "."] + list(args),
                           capture_output=True, timeout=_left(deadline, GIT_S), input=said)
    if r.returncode not in ok:
        _raise("git %s in the ask poll's mirror: exit %d" % (args[0], r.returncode))
    return r.returncode, r.stdout


def _text_at(repo, deadline, spec):
    return _git(repo, deadline, "cat-file", "blob", spec)[1].decode("utf-8", "replace")


class _Bounded:
    """`subprocess` as this file's load of keel sees it: each of its gits ends by DEADLINE, its batch read too, which keel
    times by itself."""
    deadline = 0

    def __getattr__(self, name):
        return getattr(subprocess, name)

    def run(self, *args, timeout=None, **kw):
        if kw.get("text"):
            kw["errors"] = "replace"   # one odd byte in a commit's message is no failed read
        return subprocess.run(*args, timeout=_left(self.deadline, timeout or GIT_S), **kw)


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
        return {"guard": self.guard, "queue": self.queue, "prs": self.prs, "mirror": self.mirror, "head": self.head,
                "docs": self.docs}

    def _once(self, name, fn, *args):
        if name not in self._kept:
            try:
                self._kept[name] = (fn(*args), None)
            except adoptlib.Unread as e:
                self._kept[name] = (None, str(e))
            except Exception as e:   # noqa: BLE001  # cq: broad-except kept as orphanlib.read says it, never read twice
                self._kept[name] = (None, type(e).__name__)
        value, why = self._kept[name]
        if why is not None:
            raise _Shared(why)
        return value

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
            raise _Unasked("its scope's shared queue is not reached from here")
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

    # ---- mirror

    def mirror(self, repo, deadline):
        """Main's commit in the ask poll's mirror of REPO, once that is a bare clone holding every blob and commit: an old partial one
        reads a doc it lacks as a failed read, or fetches it."""
        top = _mirror(repo)
        if not os.path.isdir(top) or os.path.islink(top):
            _raise("the ask poll holds no mirror of it here")
        if _git(repo, deadline, "rev-parse", "--is-bare-repository")[1].strip() != b"true":
            _raise("the ask poll's mirror is no bare clone")
        keys = [row.split(b"\n")[0].decode("utf-8", "replace") for row in _git(
            repo, deadline, "config", "--local", "--list", "-z")[1].split(b"\0")]
        if any(PARTIAL.fullmatch(k) for k in keys) or any(
                n.endswith(".promisor") for n in os.listdir(top / "objects" / "pack")):
            _raise("the ask poll's mirror is a partial clone")
        if _git(repo, deadline, "rev-parse", "--is-shallow-repository")[1].strip() != b"false":
            _raise("the ask poll's mirror is a shallow clone")   # a doc's history would end at the cut, unsaid
        for ref in ("refs/heads/main", "refs/heads/master"):   # the poll's own rule
            # a main that stands and does not read is no word for the master beside it
            if not _git(repo, deadline, "rev-parse", "-q", "--verify", ref, ok=(0, 1))[0] or os.path.isfile(top / ref):
                return orphanlib.Mirror(_git(repo, deadline, "rev-parse", "-q", "--verify", ref + "^{commit}")[1].decode().strip())
        _raise("the ask poll's mirror holds no main")

    # ---- head

    def head(self, repo, deadline, pr, mirror):
        """When PR's head was committed, where the mirror's branch stands at the head GitHub names."""
        ref = "refs/heads/" + pr.branch
        rows = _git(repo, deadline, "for-each-ref", "--format=%(refname) %(objectname) %(committerdate:unix)", ref)[1]
        for name, sha, at in (row.rsplit(" ", 2) for row in rows.decode("utf-8", "replace").splitlines()):
            if name == ref:   # the pattern takes the branches below it too
                return orphanlib.Head(float(at)) if sha == pr.sha else _raise(
                    "the ask poll's mirror holds another head of the branch")
        _raise("the ask poll's mirror does not hold the branch")

    # ---- docs

    @staticmethod
    def _keel():
        """keel, two of its reads replaced in this load alone: where git failed or lacks a version, that is no word that a
        doc was not moved or not there."""
        exe = helmlib.peer("keel") or _raise("keel is not installed here")
        keel = helmlib._common().load_source("keel_for_orphans", str(exe))
        keel.subprocess, batch = _Bounded(), keel._blobs_at

        def renamed_from(top, parent, sha, rel, unread=None):
            r = keel.subprocess.run(["git", "-C", str(top), "diff", "-M", "--name-status", "-z", "--diff-filter=R",
                                     parent, sha], capture_output=True, stdin=subprocess.DEVNULL)
            if r.returncode:
                _raise("git diff in the ask poll's mirror: exit %d" % r.returncode)
            row = r.stdout.split(b"\0")   # bytes: a name may hold a carriage return, or be no UTF-8
            old = dict(zip(row[2::3], row[1::3])).get(os.fsencode(rel))
            return None if old is None else os.fsdecode(old)

        def blobs_at(top, specs):
            got = batch(top, specs)
            for spec, (oid, _) in zip(specs, got):
                rev, path = spec.split(":", 1)
                if oid is None and " blob " in keel.git(top, "ls-tree", "-z", rev, "--", path).stdout.split("\t")[0]:
                    _raise("the ask poll's mirror lacks an older version of a doc")
            return got
        keel.renamed_from, keel._blobs_at = renamed_from, blobs_at
        return keel

    def docs(self, repo, deadline, pr, mirror):
        """The D-items of the docs PR's head added or changed since it left main, and whether its brief holds park's fix
        round. Git lists the docs from both trees, so each stands at the head, and one that does not read then is a failed
        read."""
        keel = self._once("keel", self._keel)
        keel.subprocess.deadline = deadline
        names = _git(repo, deadline, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=AM",
                     "%s...%s" % (mirror.base, pr.sha))[1]
        items, fix_round = [], False
        for rel in (os.fsdecode(n) for n in names.split(b"\0") if n.endswith(b".md")):
            if not helmlib.not_an_ask(rel):
                text = _text_at(repo, deadline, "%s:%s" % (pr.sha, rel))
                if orphanlib.is_brief(pr.branch, rel) and orphanlib.PARK_RE.search(_unfenced(keel, text)):
                    fix_round = True
                if "➤ Answer" in text:   # the poll's own rule: no such mark, no ask
                    items += self._items(keel, repo, pr, rel, text)
        return orphanlib.Docs(tuple(items), fix_round)

    @staticmethod
    def _items(keel, repo, pr, rel, text):
        """Each Item of the doc REL. One is open by its text, or by its history: a no-pick answer holds past a session's edit
        of the box until the owner or a design pass releases it."""
        lines, items, _ = _parse(keel, text)
        holds, void = {}, {}
        if items:
            try:
                with _mirror_env():
                    holds = keel.nopick_holds(_mirror(repo), pr.sha, rel, retired=void)
            except adoptlib.Unread:
                raise
            except Exception as e:   # noqa: BLE001  # cq: broad-except its message names the doc: its type alone is said
                _raise("keel did not read the history of an answer (%s)" % type(e).__name__)
        out = []
        for it in items:
            cls, pick = keel.item_pick_of(it)
            out.append(orphanlib.Item(
                rel, it["n"], it["title"], bool((it.get("answer") or "").strip()),
                not keel.answered(it, lines) or it["id"] in holds, it["id"] in void,
                {"letter": pick, "set": "set %s" % pick, "recommended": cls}.get(cls) or ""))
        return out


def _unfenced(keel, text):
    lines = text.split("\n")
    mask = keel.fence_mask(lines)
    return "\n".join(line for k, line in enumerate(lines) if k not in mask)


def _parse(keel, text):
    try:
        return keel.parse(text)
    except Exception:   # noqa: BLE001  # cq: broad-except keel's Stop, and whatever a torn doc raises in it
        _raise("keel cannot parse a doc it changed")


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
    labels, body = x.get("labels"), x.get("body", 0)
    if not isinstance(labels, list) or not all(_text(n, "name") for n in labels):
        _raise("an open PR came with no labels")
    if not isinstance(x.get("number"), int):
        _raise("an open PR came with no number")
    if body is not None and not isinstance(body, str):   # GitHub's empty one is null
        _raise("an open PR came with no body")
    names = tuple(n["name"] for n in labels)
    return orphanlib.PR(x["number"], branch, sha, names, _owner_hold(names, body or ""))


def _owner_hold(labels, body):
    """The label R8 calls an owner's hold, "" for none: `lander-hold`, or a `hold` that no note of the core's in the body
    explains. A tool may have set either (a held launch, the lander): it says the PR is held, not who held it."""
    if "lander-hold" in labels:
        return "lander-hold"
    return orphanlib.HOLD if orphanlib.HOLD in labels and not any(
        note in body for note in helmlib._common().HOLD_NOTES) else ""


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


def sweep(deadline=None, names=None):
    """(results, skipped, unreached): orphanlib.gather's answer for each repo cloned here, and how many confidential
    scopes' named queues have no store here. NAMES, where given, are the only repos read, in its order; one the
    deadline cut off is an Unread with `cut` set. Raises orphanlib.Unread where the guard does not read: no repo is listed then (R18)."""
    deadline = deadline or time.time() + DEADLINE
    readers = Readers()
    reads, known = readers.inputs(), {}
    orphanlib.read("guard", reads, None, deadline)
    listed, skipped = repos(readers.registry())
    names = listed if names is None else [name for name in names if name in listed]
    for name in names:
        # each guard before the first network read: a repo the deadline cuts off is still named, or fenced
        with contextlib.suppress(orphanlib.Unread):   # gather reads it again, and says why
            known[name] = {"guard": orphanlib.read("guard", reads, name, deadline)}
    results = []
    for name in names:
        got = orphanlib.gather(name, reads, deadline, known.get(name))
        # the first repo had the whole pass, so one that used it up is slow itself; any later one was cut by those ahead
        if isinstance(got, orphanlib.Unread):
            got.cut = bool(results) and deadline - time.time() < SPENT_S
        results.append(got)
    try:
        unreached = len(readers.unreached())
    except adoptlib.Unread:
        unreached = 0   # the queue is unread for every repo a scope could hide, or no repo was read at all
    return results, skipped, unreached


# ---- the overlap hint -------------------------------------------------------------------------------------

def overlap(row, shot, deadline, trees):
    """The orphanlib.Overlap of ROW, a finished row of the Snapshot SHOT, or None where a read of it failed: a hint costs
    no row its class. A later PR whose head or fork point does not list is named as unread and the rest compared: the
    mirror trails GitHub by minutes and never holds a fork's head, so one such PR would leave every older row of a busy
    repo without a hint. A timeout costs the whole hint. TREES: a dict the caller keeps for the pass, as rows share main and the later PRs."""
    try:
        return _overlap(row, shot, deadline, trees)
    except Exception:   # noqa: BLE001  # cq: broad-except any fault here is a hint not read, and the report says so
        return None


def _overlap(row, shot, deadline, trees):
    main = shot.mirror.base

    def of(sha):
        """The commit's files, and those where it left main."""
        if (row.repo, main, sha) not in trees:
            trees[row.repo, main, sha] = _git(row.repo, deadline, "merge-base", main, sha)[1].decode().strip()
        return _tree(row.repo, deadline, sha, trees), _tree(row.repo, deadline, trees[row.repo, main, sha], trees)
    new, old = of(row.sha)
    # a later PR alone, as work moves forward and two branches never each hold the other's, and only what it adds itself:
    # one that left main before main changed a landed line would hold more of the work than main does
    places, unread = [("main", _tree(row.repo, deadline, main, trees), {})], []
    for pr in (pr for pr in sorted(shot.prs) if pr.number > row.number):
        try:
            places.append((pr.number, *of(pr.sha)))
        except adoptlib.Unread:   # never another commit in its place, such as its ref's in the mirror
            unread.append(pr.number)
    paths = [p for p in set(old) | set(new) if old.get(p) != new.get(p) and not LISTS.match(p)]
    blobs = _lines(row.repo, deadline, {t[p] for t in [old, new] + [t for _, *both in places for t in both]
                                          for p in paths if p in t})

    def at(tree, path):
        """The lines of PATH there, None for a binary."""
        return blobs[tree[path]] if path in tree else frozenset()
    paths = [p for p in paths if at(old, p) is not None and at(new, p) is not None]
    adds, removes = {p: at(new, p) - at(old, p) for p in paths}, {p: at(old, p) - at(new, p) for p in paths}
    best, most = None, -1
    for where, tree, had in places:
        _left(deadline, GIT_S)
        there = {p: at(tree, p) or frozenset() for p in paths}
        own = sum(len(adds[p] & there[p] - (at(had, p) or frozenset())) for p in paths)
        if own > most:   # main first, then the earliest PR that adds more; what stands there is counted whole
            most, best = own, orphanlib.Overlap(
                where, sum(len(adds[p] & there[p]) for p in paths), sum(map(len, adds.values())),
                sum(len(removes[p] & there[p]) for p in paths), tuple(unread))
    return best


def _tree(repo, deadline, sha, trees):
    """{path: blob} of the commit SHA. The listing says what is not there: `cat-file --batch` calls a blob the mirror
    lost and a path the commit never had by one word."""
    if (repo, sha) not in trees:
        rows = [row.split(b"\t", 1) for row in _git(repo, deadline, "ls-tree", "-r", "-z", sha)[1].split(b"\0") if row]
        trees[repo, sha] = {sys.intern(os.fsdecode(path)): sys.intern(meta.split()[2].decode())
                            for meta, path in rows if meta.split()[1] == b"blob"}   # the rest are submodules
    return trees[repo, sha]


def _lines(repo, deadline, blobs):
    """{blob: its lines, None for a binary} in one read. A line of three characters or fewer is left out: a brace or a
    blank stands everywhere."""
    blobs, got, at = sorted(blobs), {}, 0
    out = _git(repo, deadline, "cat-file", "--batch", said="".join(b + "\n" for b in blobs).encode())[1]
    for blob in blobs:
        head, _, _ = out[at:at + 200].partition(b"\n")
        words = head.split()
        if words[:2] != [blob.encode(), b"blob"]:
            _raise("the ask poll's mirror lacks a version of a file")
        start = at + len(head) + 1
        at = start + int(words[2]) + 1
        if len(out) < at:
            _raise("the ask poll's mirror gave a file cut short")
        text = out[start:at - 1]
        got[blob] = None if b"\0" in text else frozenset(
            line.rstrip() for line in text.split(b"\n") if len(line.strip().decode("utf-8", "replace")) > 3)
    return got
