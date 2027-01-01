"""Whether a folder is an open checkout: the one question the mirror's push asks of every folder a session worked in.

`snapshot()` reads the registry and the guard list once; `place(cwd, snap)` answers ("open", key) only where the folder
stands, git names the `.git` folder of a registered open checkout for it with no nearer `.git`, no confidential entry
takes it, and the guard list does not withhold it. Every other answer is (a reason, None):

    confidential, holds a confidential place, no git answer, nearer .git, another repository    it is not an open place
    gone, unread                                                                                nobody can tell now
    guarded                                                                                     open but for the guard list

A path is walked by the core's `nolookup` before anything looks it up, so nothing under the network root is ever
touched, by this file or by the git it runs. Texts are compared with case and accents folded, as a Mac's disk compares
names; the two compares that decide `open` are exact, or ask the disk.
The rule, its probe and its stated limits: docs/mirror-push-split-2026-12-25.md, S1. Python 3.9, stdlib only.
"""
from __future__ import annotations

import errno
import fnmatch
import glob
import os
import stat
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, NamedTuple, Optional

import common
import nolookup

GIT_WAIT = 2   # seconds for the one git call
NOT_THERE = (errno.ENOENT, errno.ENOTDIR, errno.ELOOP)
# what git opens in a repository's folder, or a worktree's, to say whose it is
GIT_READS = ("HEAD", "config", "config.worktree", "commondir", "objects", "refs")


class Refused(ValueError):
    """The registry or the guard list does not read: no place can be judged."""


class _Not(Exception):
    """Why a folder is no open place."""


class Snapshot(NamedTuple):
    closed: frozenset[str]   # confidential places: `roots`, and what a glob takes on this disk, or on the network by text
    roots: frozenset[str]    # those an entry with no wildcard or a registered key names, in each spelling: a folder above holds it
    globs: tuple[str, ...]   # the confidential globs as absolute patterns, their literal part escaped
    whole: bool              # every folder a confidential entry leads through was read
    mains: dict[str, list[str]]              # an open checkout's real path: its registered keys
    guarded: Callable[..., bool]             # (keys, texts, paths that may be looked up): the guard list withholds one
    reg: dict[str, Any]                      # the registry this was read from, for a caller that asks the core's fence too

    def closes(self, *texts: str) -> None:
        """Raise where a confidential entry takes one of the absolute TEXTS, or a confidential place lies below one."""
        if any(_inside(t, self.closed, self.globs) for t in texts):
            raise _Not("confidential")
        if any(common._under(c, t) for t in texts for c in self.roots):
            raise _Not("holds a confidential place")


def _norm(path: str) -> str:
    return "/" + os.path.normpath(path).lstrip("/")


def _sayable(text: str) -> bool:
    """A name a disk can hold. Apple's Python 3.9 looks up one that is none without an error."""
    try:
        return b"\0" not in os.fsencode(text)
    except UnicodeError:
        return False


def _match(text: str, pattern: str) -> bool:
    return fnmatch.fnmatchcase(text, pattern) or fnmatch.fnmatchcase(common._fold(text), common._fold(pattern))


def _inside(path: str, places: Iterable[str], globs: Iterable[str]) -> bool:
    """PATH is one of PLACES, or a glob takes it, or either holds for a folder above it."""
    parts = path.split("/")
    above = ["/".join(parts[:i]) for i in range(2, len(parts) + 1)]
    return any(common._under(path, c) for c in places) or any(_match(a, g) for g in globs for a in above)


def _split(entry: str) -> tuple[str, list[str]]:
    """(the literal folders an entry starts with, the parts from its first wildcard on), a `..` there folded."""
    head: list[str] = []
    tail: list[str] = []
    for part in entry.split("/"):
        if part in ("", "."):
            continue
        if tail and part == "..":
            tail.pop()
        else:
            (tail if tail or common.is_glob(part) else head).append(part)
    return "/".join(head), tail


@dataclass
class _Closed:
    """What the confidential entries name, gathered entry by entry."""
    places: set[str] = field(default_factory=set)
    roots: set[str] = field(default_factory=set)
    globs: list[str] = field(default_factory=list)
    whole: bool = True

    def read(self, call: Callable[[str], Any], path: str) -> Any:
        """CALL(PATH), or None; a folder that is there and does not answer leaves the entries unread."""
        try:
            return call(path)
        except OSError as e:
            self.whole = self.whole and e.errno in NOT_THERE
            return None

    def entry(self, base: str, entry: str) -> None:
        head, tail = _split(entry)
        head = os.path.join(base, head)
        look, _ = nolookup.walk(head)
        real = nolookup.land(head)[0]   # its text alone where the walk ends on the network
        spelled = {_norm(head), _norm(real)}
        if not tail:
            self.roots |= spelled
            if look is not None:
                self.read(os.stat, look)
            return
        for s in sorted(spelled):   # a folder may hold a wildcard in its own name: the entry's own text closes too
            self.globs += [os.path.join(glob.escape(s), *tail), glob.escape(os.path.join(s, *tail))]
        if look is not None:
            self.listed({real: spelled}, tail)
            self.listed({real: spelled}, tail, literal=True)
        path = os.path.join(base, entry)
        plook, _ = nolookup.walk(path)
        if plook is not None and self.read(os.lstat, plook):
            self.read(os.stat, plook)
            self.places.add(_norm(nolookup.land(path)[0]))

    def _add_nas_hit(self, names: set[str], text: str, rest: list[str], literal: bool = False) -> None:
        if rest:
            if literal:
                self.places |= {_norm(os.path.join(p, *rest)) for p in names | {_norm(text)}}
                return
            self.globs.append(os.path.join(glob.escape(text), *rest))
            for s in sorted(names):
                self.globs.append(os.path.join(glob.escape(s), *rest))
            if not any(common.is_glob(r) for r in rest):
                self.places |= {_norm(os.path.join(p, *rest)) for p in names | {_norm(text)}}
        else:
            self.places |= names | {_norm(text)}

    def listed(self, folders: dict[str, set[str]], tail: list[str], literal: bool = False) -> None:
        """What the glob TAIL (or literal-wildcard TAIL when LITERAL is True) takes below FOLDERS ({real: {spelled}})
        on this disk, by real path and by each link spelling: a link's target closes too. As glob.glob lists it, but
        for case, and stopping at the network, where the parts left stay a pattern."""
        for i, part in enumerate(tail):
            rest = tail[i + 1:]
            found: dict[str, set[str]] = {}
            for folder, prefixes in folders.items():
                nas_name: Optional[str] = None
                if literal or not common.is_glob(part):
                    cur = os.path.join(folder, part)
                    clook, ctext = nolookup.walk(cur)
                    if clook is None and nolookup.land(cur)[1] and _norm(cur) == _norm(ctext):
                        st = self.read(os.stat, folder)
                        if st is not None and stat.S_ISDIR(st.st_mode):
                            self._add_nas_hit({_norm(os.path.join(pre, part)) for pre in prefixes}, ctext, rest, literal=literal)
                        nas_name = part
                for name in self.read(os.listdir, folder) or ():
                    if name == nas_name:
                        continue
                    if literal:
                        if name != part and common._fold(name) != common._fold(part):
                            continue
                    elif not _match(name, part) or (name[0] == "." and part[0] != "."):
                        continue
                    path = os.path.join(folder, name)
                    names = {_norm(os.path.join(pre, name)) for pre in prefixes}
                    look, text = nolookup.walk(path)
                    if look is not None:
                        self.read(os.stat, look)   # a link that cannot be followed: where it leads is not known
                        landed = _norm(nolookup.land(path)[0])
                        found.setdefault(landed, set()).update(names | {landed})
                    else:
                        self._add_nas_hit(names, text, rest, literal=literal)
            folders = found
        for folder, prefixes in folders.items():
            self.places |= prefixes | {_norm(folder)}

    def takes(self, path: str) -> bool:
        return _inside(path, self.places | self.roots, self.globs)


class _Names:
    """The guarded names by their text and by where they stand, over the whole registry: a name or key on the network still
    withholds a local clone of its last part or its GitHub slug. Folded, and an alias followed, as the core's
    repo_action_guard does, which cannot be asked where a name or key leads to the network. It withholds more in two shapes:
    a worktree whose own folder has a guarded name, and a path outside the projects folder that starts with a guarded key."""

    def __init__(self, bases: list[str]) -> None:
        self.bases = bases
        self.parts: set[str] = set()
        self.seqs: set[tuple[str, ...]] = set()
        self.places: set[str] = set()

    def rel(self, name: str) -> tuple[tuple[str, ...], bool]:
        """(NAME's folded parts, below the projects folder where it lies there; whether it is a path outside it)."""
        name, outside = os.path.expanduser(name.strip()), False
        if os.path.isabs(name):
            name = _norm(name)
            base = next((b for b in self.bases if common._under(name, b)), "")
            other = None if base else common.projects_rel(name)   # another home's projects folder, by its text
            outside = not base and not other
            name = other or "/".join(name.split("/")[len(base.rstrip("/").split("/")):])
        return common._guard_parts(common._norm_guard_rel(name)), outside

    @staticmethod
    def slug(raw: str) -> tuple[str, ...]:
        return common._guard_parts(common._norm_guard_rel(common._guard_slug(raw) or raw))

    def add(self, name: str, spelled: Iterable[str]) -> None:
        """Withhold the folder NAME, whose path is SPELLED so: a path by its checkout's key, a name of one part anywhere."""
        self.places.update(spelled)
        if os.path.isabs(os.path.expanduser(name)):
            keys = (self.rel(common._strip_wt_rel(p)) for p in spelled)
            self.seqs |= {parts for parts, outside in keys if not outside} - {()}
            return
        parts, _ = self.rel(name)
        if len(parts) == 1:
            self.parts.add(parts[0])
        else:
            self.seqs |= {parts} - {()}

    def hit(self, *names: str) -> bool:
        # a path in another home's projects folder stands for the one here too, which may be a link
        here = [common.projects_rel(name) for name in names if os.path.isabs(name)]
        for name in (*names, *(_norm(nolookup.land(os.path.join(str(common.PROJECTS), rel))[0]) for rel in here if rel)):
            parts, outside = self.rel(name)
            tree = next((parts[i + 3:] for i in range(len(parts)) if parts[i:i + 2] == (".claude", "worktrees")), ())
            if (any(p in self.parts for p in parts) or any(s in (parts[:len(s)], tree[:len(s)]) for s in self.seqs)
                    or outside and any(len(s) > 1 and common._seq_in_parts(s, parts) for s in self.seqs)
                    or os.path.isabs(name) and any(common._under(name, p) for p in self.places)):
                return True
        return False

    def follow(self, repos: dict[str, Any], reals: dict[str, str], loops: set[str]) -> None:
        """Withhold each key that shares a name, a GitHub slug or, by its real path in REALS, a place with a withheld one,
        as one of LOOPS is: the core cannot read it."""
        rows = [(k, self.rel(common._strip_wt_rel(k) if os.path.isabs(k) else k)[0], {
            common._guard_entry_slug(spec)[1], self.slug(k) if common._guard_slug(k) else ()} - {()})
                for k, spec in repos.items() if k in reals]
        size = (-1, -1)
        while size != (len(self.seqs), len(self.places)):
            size = len(self.seqs), len(self.places)
            for key, parts, slugs in rows:
                if key in loops or self.hit(key, reals[key]) or any(s in self.seqs or s[-1] in self.parts for s in slugs):
                    self.seqs |= ({parts} | slugs) - {()}
                    self.places.add(reals[key])


def _registry() -> dict[str, Any]:
    try:
        reg, torn = common.read_registry()
    except RecursionError:   # nested past what the parser takes
        reg, torn = None, True
    if torn:
        raise Refused("the registry does not read")
    if reg is None:
        if common.overlay_installed(dangling_too=True) or common.repos_json() is not None:
            raise Refused("the registry is missing")
        return {}
    if any(reg.get(k) is not None and not isinstance(reg[k], dict) for k in ("repos", "scopes")):
        raise Refused("the registry's repos or scopes do not read")
    named = reg.get("guarded")
    if named is not None and not (isinstance(named, list) and all(isinstance(g, str) for g in named)):
        raise Refused("the registry's guarded list does not read")
    if not all(_sayable(t) for t in [*(reg.get("repos") or {}), *(named or []), *common.confidential_entries(reg=reg)]):
        raise Refused("the registry holds a name no disk can hold")
    return reg


def _core_reads(path: str) -> bool:
    """The core's guard may be asked of PATH: it strips a name and reads a backslash as a slash, and looks up the path's
    folded text too, and the one below this projects folder that another home's stands for, none of which may be away."""
    if "\\" in path or any(part != part.strip() for part in path.split("/")):
        return False
    texts = {path, os.path.normpath(path)}
    texts |= {os.path.join(str(common.PROJECTS), rel) for rel in map(common.projects_rel, texts) if rel}
    return not any(map(_away, texts))


def _guard(reg: dict[str, Any], local: dict[str, Any], reals: dict[str, str], loops: set[str],
           bases: list[str]) -> Callable[..., bool]:
    """Snapshot.guarded. LOCAL: the registry's repos without those on the network. REALS: where each key's path lands. LOOPS:
    the keys whose links lead round."""
    lines, bad = common._read_guarded_config()
    if bad or not all(_sayable(g) for g in lines or ()):
        raise Refused("the guard list does not read")
    if "untied" in common.guard_kinds(reg, lines).values():
        raise Refused("the guard list holds an address no registered repo gives")
    names, asked = _Names(bases), []
    for name in common.guarded_raw(reg, lines):
        if common._guard_slug(name):
            names.seqs.add(names.slug(name))
            if not common._GUARD_BARE_HOST.match(name):
                continue
        path = os.path.join(str(common.PROJECTS), os.path.expanduser(name))
        asked.append(path)
        names.add(name, {_norm(path), _norm(nolookup.land(path)[0])})
    names.follow(reg.get("repos") or {}, reals, loops)
    # The core's guard looks up each guarded name (`transcripts` always among them), key and path: never built where one of
    # them would lead it to the network, nor where it, or a path it is asked of, reads as another; nor where an address is
    # given by a repo on the network alone, which its copy of the registry leaves out.
    asked += [os.path.join(str(common.PROJECTS), k) for k in local]
    core, copy = None, {"repos": local, "guarded": reg.get("guarded"), "scopes": {name: {} for name in reg.get("scopes") or {}}}
    if all(map(_core_reads, asked)) and "untied" not in common.guard_kinds(copy, lines).values():
        guard = getattr(common, "repo_action_guard", None)
        if guard is None:
            raise Refused("the regatta core predates repo_action_guard: update the regatta plugin")
        core = guard(parsed=(copy, False))
        if core.unreadable:
            raise Refused("the guard list does not read")

    def guarded(keys: list[str], texts: list[str], paths: list[str]) -> bool:
        return names.hit(*keys, *texts, *paths) or core is not None and core(*keys, *filter(_core_reads, paths))
    return guarded


def snapshot() -> Snapshot:
    """The registry and the guard list as they read now, for any number of place() calls. Raises Refused where either
    is torn, malformed or missing beside an overlay."""
    reg = _registry()
    projects = str(common.PROJECTS)
    bases = list(dict.fromkeys((_norm(projects), _norm(nolookup.land(projects)[0]))))
    closed = _Closed()
    entries = [os.path.expanduser(e) for e in common.confidential_entries(reg=reg)]
    for entry in entries:
        for base in ["/"] if os.path.isabs(entry) else bases:
            closed.entry(base, entry)
    local: dict[str, Any] = {}
    reals: dict[str, str] = {}
    loops: set[str] = set()
    mains: dict[str, list[str]] = {}
    for key, spec in (reg.get("repos") or {}).items():
        if not key.strip():
            continue
        path = os.path.join(projects, os.path.expanduser(key))
        look, _ = nolookup.walk(path)
        reals[key] = real = _norm(nolookup.land(path)[0])
        by_path = os.path.isabs(os.path.expanduser(key))
        if look is not None:
            local[real if by_path else key] = spec
            if _loops(look):
                loops.add(key)
        spelled = {real, _norm(path)} | {_norm(os.path.join(b, key)) for b in bases if not by_path}
        # the key's own text too, its `..` kept, as the core's entry_takes reads it, which would look an absolute entry up
        typed = [key, *(os.path.join(b, key) for b in bases), *(str(Path(b, key)) for b in bases)]
        if any(common.is_glob(e) and _match(t, e) for e in entries for t in typed) or any(closed.takes(s) for s in spelled):
            closed.roots |= spelled
            if look is not None:
                closed.read(os.stat, look)   # a link that cannot be followed: where it leads is not known
        elif look is not None and not by_path:
            mains.setdefault(real, []).append(key)
    return Snapshot(frozenset(closed.places | closed.roots), frozenset(closed.roots), tuple(dict.fromkeys(closed.globs)),
                    closed.whole, mains, _guard(reg, local, reals, loops, bases), reg)


def _loops(look: str) -> bool:
    try:
        os.stat(look)
    except OSError as e:
        return e.errno == errno.ELOOP
    return False


def _standing(cwd: str, look: str) -> str:
    """The real path of the folder CWD, looked up as LOOK. A folder before a `..` must stand too: LOOK leaves out what
    stood before a passage through the network."""
    parts = [x for x in cwd.split("/") if x not in ("", ".")]
    before = (nolookup.walk("/" + "/".join(parts[:i]))[0] for i, part in enumerate(parts) if part == "..")
    try:
        for path in (*before, look):
            if path is not None and not stat.S_ISDIR(os.stat(path).st_mode):
                raise _Not("gone")
        return os.path.realpath(look)
    except OSError as e:
        raise _Not("gone" if e.errno in NOT_THERE else "unread") from e


def _up(folder: str) -> Iterator[str]:
    yield folder
    while folder != "/":
        folder = os.path.dirname(folder)
        yield folder


def _away(path: str) -> bool:
    """A lookup of PATH as typed would end on the network or pass through it."""
    return nolookup.walk(path)[0] != path


def _named(path: str) -> str:
    """The path a `.git` or `commondir` file holds, as git reads it; "" where there is no such file."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return ""
        with open(path, "rb") as f:
            return os.fsdecode(f.read(65536).split(b"\0")[0].rstrip(b"\r\n"))
    except OSError:
        return ""


def _repo_away(git: str) -> bool:
    """git, reading the repository's folder GIT, or the one its `commondir` names, would touch the network."""
    if _away(git) or any(_away(os.path.join(git, n)) for n in GIT_READS):
        return True
    shared = os.path.join(git, _named(os.path.join(git, "commondir")))
    return _away(shared) or any(_away(os.path.join(shared, n)) for n in GIT_READS)


def _git_away(folder: str) -> bool:
    """git, asked about FOLDER, would touch the network: every `.git` up to `/` counts, since git climbs past one that is
    no repository, and so does each folder there with a `HEAD`, which git tries as a bare one. Each path is walked before it
    is opened."""
    for above in _up(folder):
        git = os.path.join(above, ".git")
        if _away(git):
            return True
        named = _named(git)
        if named.startswith("gitdir: "):
            git = os.path.join(above, named[len("gitdir: "):])
        if _repo_away(git) or os.path.lexists(os.path.join(above, "HEAD")) and _repo_away(above):
            return True
    return False


def _git(folder: str) -> tuple[str, str]:
    """(the repository's folder, the checkout's top) as git answers for FOLDER, both by real path."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["LC_ALL"] = "C"
    try:
        r = subprocess.run(["git", "-C", folder, "rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel"],
                           capture_output=True, timeout=GIT_WAIT, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        raise _Not("unread") from e
    # a `.git` file naming a folder that is gone: "not a git repository: <folder>", said in new words by git 2.56
    if b"not a git repository" in r.stderr or b"gitfile does not point to a valid repository" in r.stderr:
        raise _Not("no git answer")
    if b"this operation must be run in a work tree" in r.stderr:
        raise _Not("another repository")
    out = [os.fsdecode(x) for x in r.stdout.split(b"\n")]
    if r.returncode or len(out) != 3 or not out[0] or not out[1]:
        raise _Not("unread")
    if _away(out[0]) or _away(out[1]):
        raise _Not("no git answer")
    return os.path.realpath(out[0]), os.path.realpath(out[1])


def _nearest(folder: str) -> str:
    """The nearest folder at or above FOLDER with a `.git` of any kind; "" where one of them cannot be searched."""
    for above in _up(folder):
        try:
            os.lstat(os.path.join(above, ".git"))
            return above
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            return ""
    raise _Not("no git answer")


def _same(a: str, b: str) -> bool:
    """One folder: the same text, or two letter cases of it that the disk says are one. Never by the fold alone, which would
    open the wrong repository on a disk that tells the cases apart."""
    try:
        return a == b or common._fold(a) == common._fold(b) and os.path.samestat(os.stat(a), os.stat(b))
    except OSError:
        return False


def _open_key(cwd: str, snap: Snapshot) -> str:
    look, text = nolookup.walk(cwd)
    texts = [_norm(cwd), _norm(text)]
    snap.closes(*texts)
    if look is None:
        raise _Not("no git answer")
    real = _standing(cwd, look)
    snap.closes(real)
    if _git_away(real):
        raise _Not("no git answer")
    repo, top = _git(real)
    near = _nearest(real)
    if near and not _same(near, top):
        raise _Not("nearer .git")
    main = os.path.dirname(repo) if os.path.basename(repo) == ".git" else repo
    mapped = _norm(os.path.join(main, os.path.relpath(real, near or top)))   # the folder's place in the main checkout
    landed = _norm(nolookup.land(mapped)[0])   # a link there leads where this folder does not, and closes it all the same
    snap.closes(top, main, mapped, landed)
    keys: Optional[list[str]] = snap.mains.get(main) or next((k for m, k in snap.mains.items() if _same(m, main)), None)
    if main == repo or not os.path.isdir(repo) or not keys:
        raise _Not("another repository")
    if not near or not snap.whole:
        raise _Not("unread")
    if snap.guarded(keys, [*texts, mapped], [real, top, main, landed]):
        raise _Not("guarded")
    return keys[0]


def place(cwd: str, snap: Snapshot) -> tuple[str, Optional[str]]:
    """("open", the registry key of the checkout CWD lies in), or (why it is no open place, None)."""
    if not (isinstance(cwd, str) and cwd.startswith("/") and _sayable(cwd)):
        return "no git answer", None
    try:
        return "open", _open_key(cwd, snap)
    except _Not as why:
        return str(why), None
