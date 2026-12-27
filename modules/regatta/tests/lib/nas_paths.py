"""The shared parts of the cases on paths near the NAS root: a scratch tree with a scratch root, seeded paths through and
around it, and a spy that counts the lookups under it (docs/vendor-nas-write-guard-redo-2026-12-24.md, S2). Read by the
core's nolookup_walk.py; lighthouse's and wharf's cases on the same paths take it from here. Nothing in it reads a
real NAS, a real config dir or a host's key.

The tree, under a folder T that need not exist:

    T/real/                       a plain folder
    T/lnk  -> real                a link above the root (one spelling of the root's parent)
    T/lnk2 -> real                a second one, which no key names
    T/real/nasroot/               the scratch root
        share/closed/x            a closed folder on the share
        share/plans/x             a record folder on the share
        share/open/f              an open file
        share/.git/config         a .git on the share
        share/in2loc -> T/real/closed-local     a link on the share into a closed local folder
        share/out -> T/real/w     a link on the share to an open local folder
        share/scope/secret.md     a confidential scope's checkout on the share
        share/scope/esc -> T/real/w   a link inside that checkout that leads out of it
    T/real/closed-local/x         a closed local folder
    T/real/nas-w/                 a folder beside the root whose name starts like it
    T/real/u/S -> ../nas-w        a link to a folder beside the root (S/.. is the root's parent)
    T/real/u/L -> ../nasroot/share        a local link into the root
    T/real/u/P -> ..              a local link to the root's parent
    T/real/u/G -> ../nasroot/share/.git   a local link to a .git on the share
    T/real/u/T -> ../nasroot/../w         a local link through the root and out again
    T/real/n0 -> nasroot/../w, n1 -> n0/../n0 … n6, u/N -> ../n6   the same, nested
    T/real/u/M -> T/../repo       a link that goes on past that one
    T/real/loop -> loop           a link loop
    T/real/u/v/  T/real/w/r/  T/real/repo/  T/real/home/     plain folders
"""
import builtins
import glob
import io
import os
import pathlib
import random

SEED = 20261224
STARTS = ["real", "lnk", "lnk2"]
PIECES = ["nasroot", "nasroot/share", "nasroot/share/..", "nasroot/..", "share", "..", "../..",
          "u/S/..", "u/L", "u/L/..", "u/L/../..", "u/P", "u/P/nasroot", "u/G", "u/v/..", "w/r/../..",
          "closed/x", "plans/x", "open/f", "in2loc/x", "out/r", ".git/config", "closed-local/x", "repo", "scope",
          "scope/esc", "../lnk", "../lnk2", "../real", "x", "loop", "missing/y",
          # links through the root and out, one nested in links that way, and a loop a `..` folds out
          "u/T", "u/M", "u/N", "u/N/..", "loop/../nasroot/..", "loop/.."]


def build(t):
    """Make the tree under `t` and return its root (spelled through `t` as given)."""
    real = os.path.join(t, "real")
    share = os.path.join(real, "nasroot", "share")
    for d in ("nasroot/share/closed", "nasroot/share/plans", "nasroot/share/open", "nasroot/share/.git",
              "nasroot/share/scope", "closed-local", "nas-w", "u/v", "w/r", "repo", "home"):
        os.makedirs(os.path.join(real, d))
    for f in ("closed/x", "plans/x", "open/f", ".git/config", "scope/secret.md", "../../closed-local/x"):
        open(os.path.join(share, f), "w").close()
    for name, target in ((t + "/lnk", "real"), (t + "/lnk2", "real"),
                         (share + "/in2loc", real + "/closed-local"), (share + "/out", real + "/w"),
                         (share + "/scope/esc", real + "/w"), (real + "/u/S", "../nas-w"),
                         (real + "/u/L", "../nasroot/share"), (real + "/u/P", ".."),
                         (real + "/u/G", "../nasroot/share/.git"), (real + "/u/T", "../nasroot/../w"),
                         (real + "/u/M", "T/../repo"),
                         (real + "/loop", "loop"), (real + "/n0", "nasroot/../w"), (real + "/u/N", "../n6")):
        os.symlink(target, name)
    for i in range(1, 7):
        os.symlink("n%d/../n%d" % (i - 1, i - 1), os.path.join(real, "n%d" % i))
    return os.path.join(real, "nasroot")


def config(t, key_by, wall_by, name="cfg"):
    """A config dir of the case's own for a guard over the tree: `lighthouse/nas` names the root by `key_by` (real, lnk),
    and the folders are spelled by `wall_by`: two closed ones, and the projects folder, which lies on the share and holds
    a confidential scope's checkout."""
    c, w = os.path.join(t, name), os.path.join(t, wall_by)
    rows = {"lighthouse/nas": os.path.join(t, key_by, "nasroot"), "regatta/owner": "Ada",
            "lighthouse/guarded-dirs": w + "/nasroot/share/closed\n" + w + "/closed-local",
            "regatta/projects": w + "/nasroot/share", "regatta/log-dir": os.path.join(t, "logs"),
            "wharf/repos.json": '{"repos": {"scope": {}}, "scopes": {"node": {"file": "n", "repos": ["scope"], '
                                '"confidential": true}}}'}
    for k, v in rows.items():
        f = os.path.join(c, k)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w") as out:
            out.write(v + "\n")
    return c


def paths(t, exhaustive=2, extra=1500, longest=6, seed=SEED):
    """The seeded paths: every run of up to `exhaustive` pieces from each start, then `extra` random longer ones. Each is
    absolute and starts at one spelling of the root's parent."""
    out, rnd = [], random.Random(seed)

    def grow(prefix, depth):
        for p in PIECES if depth else ():
            out.append(prefix + [p])
            grow(prefix + [p], depth - 1)
    for s in STARTS:
        grow([s], exhaustive)
    for _ in range(extra):
        out.append([rnd.choice(STARTS)] + [rnd.choice(PIECES) for _ in range(rnd.randint(exhaustive + 1, longest))])
    return list(dict.fromkeys(os.path.join(t, *p) for p in out))


class Spy:
    """Counts, from its making until off(), each lookup in this process that meets the real root, by where the kernel
    would go for it: the path walked part by part with the unpatched calls, each link followed (the last one too, but
    for lstat and readlink), so a path that only passes through the root counts. `under` is every lookup that went
    below the root, `at` one that met its name alone; `links` counts the links under the root that were read (what a
    judge of text alone cannot follow). The tree must stand still meanwhile: each name is placed once.
    Not seen: a DirEntry's own is_dir, is_file and stat (so os.walk's and rglob's), a glob's look at a link that leads
    nowhere, os.statvfs, os.mkdir, os.utime and a child process."""

    NAMES = ("lstat", "stat", "readlink", "scandir", "listdir", "access", "open", "chdir")

    def __init__(self, root):
        self.root, self.under, self.at, self.links = os.path.realpath(root), 0, 0, 0   # a Mac's temp folder is a link
        self.seen = {}
        self.orig = {n: getattr(os, n) for n in self.NAMES}
        self.builtin = builtins.open
        for n in self.NAMES:
            setattr(os, n, self._wrap(self.orig[n], n not in ("lstat", "readlink"), n == "readlink"))
        builtins.open = io.open = self._wrap(self.builtin, True)   # pathlib asks io's
        # classes that took os's functions when they were imported: 3.9's and 3.10's pathlib, 3.13's glob
        held = getattr(pathlib, "_NormalAccessor", None), getattr(glob, "_StringGlobber", None)
        self.kept = [(c, n, v) for c in held if c for n, v in list(vars(c).items())
                     if n in self.NAMES and getattr(c, n) in (self.orig[n], self.builtin)]
        for c, n, _ in self.kept:
            setattr(c, n, staticmethod(io.open if getattr(c, n) is self.builtin else getattr(os, n)))

    def off(self):
        for n in self.NAMES:
            setattr(os, n, self.orig[n])
        builtins.open = io.open = self.builtin
        for c, n, v in self.kept:
            setattr(c, n, v)

    def where(self, p, last=True):
        """0 the kernel never meets the root, 1 it meets the root's own name, 2 it goes below it."""
        p = os.fsdecode(p)
        p = p if p.startswith(os.sep) else os.path.join(os.getcwd(), p)
        if (p, last) not in self.seen:
            self.seen[p, last] = self._go(p, last)
        return self.seen[p, last]

    def _go(self, p, last):
        last = last or p.endswith((os.sep, os.sep + "."))   # `<link>/`: the kernel follows it
        cur, todo, met, links = os.sep, [x for x in reversed(p.split(os.sep)) if x not in ("", ".")], 0, 0
        while todo:
            part = todo.pop()
            cur = os.path.dirname(cur) if part == ".." else os.path.join(cur, part)
            met = max(met, 2 if cur.startswith(self.root + os.sep) else 1 if cur == self.root else 0)
            if part == ".." or not (todo or last):
                continue
            try:
                to = self.orig["readlink"](cur)
            except (OSError, ValueError):
                if not self._is(cur):
                    return met   # nothing there: the kernel stops
                continue
            links += 1
            if links > 40:
                return met
            cur = os.sep if to.startswith(os.sep) else os.path.dirname(cur)
            todo += [x for x in reversed(to.split(os.sep)) if x not in ("", ".")]
        return met

    def _is(self, p):
        try:
            self.orig["lstat"](p)
            return True
        except (OSError, ValueError):
            return False

    def _wrap(self, f, last, reads=False):
        def call(*a, **k):
            p = a[0] if a else k.get("path", k.get("file", "."))
            w = self.where(p, last and k.get("follow_symlinks", True)) if isinstance(p, (str, bytes, os.PathLike)) else 0
            self.under += w == 2
            self.at += w == 1
            got = f(*a, **k)
            self.links += reads and w == 2   # a read that raised was of no link
            return got
        return call

    def take(self):
        """(under, at, links) since the last take."""
        got = (self.under, self.at, self.links)
        self.under = self.at = self.links = 0
        return got


def _real(p):
    """realpath, and past the tree's link loop the text left, on every Python: since 3.13 realpath goes on reading the
    links after a loop, which no kernel and no shell does."""
    parts = p.split(os.sep)
    for i in range(2, len(parts) + 1 if "loop" in parts else 0):
        head = os.path.realpath(os.sep.join(parts[:i]))
        if os.path.islink(head):
            return os.path.normpath(os.path.join(head, *parts[i:]))
    return os.path.realpath(p)


def truth(spy, p):
    """(the real path with every link followed, whether that read a link lying under the root), the spy's counts left as
    they were. Where a `..` folded a link loop out of the text left past it, that text is read again, as a tool that
    folds the path first opens it. A loop whose target goes on (`B -> B/x`), bar the tree's own, grows at each read: it
    raises, and its case writes the text by hand."""
    saved = spy.take()
    r, was = _real(p), None
    for _ in range(20):
        if r == was:
            break
        r, was = _real(r), r
    else:
        raise ValueError("a link loop with no real path: " + p)
    links = spy.take()[2]
    spy.under, spy.at, spy.links = saved
    return r, bool(links)


def within(p, d):
    return p == d or p.startswith(d.rstrip(os.sep) + os.sep)
