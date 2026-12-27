"""The wall around a confidential scope's file writes: one bare literal `Edit(//path)` deny per other entry of the
projects folder, and per line of the scope's own list, in each member's `.claude/settings.local.json`, with the few keys
that keep a session there from being driven from afar or reporting out (cr-s4-redo S2 to S6).

The rules come from the registry, a folder listing, the list and the members' own `.git` folders alone: never from the
caller's environment, a login's folders or a git command, whose failure would drop the wall or raise it over the scope's own
paths. `sync` and `strip`, which takes the wall down again, alone run git, about the checkout's own rules file, and
write; `scopes write` calls them under its lock.
Python 3.9, stdlib only.
"""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys
from typing import Any, Callable, Mapping, NamedTuple, Optional, Sequence

import common

RULES = ".claude/settings.local.json"
LIST = ".regatta/edit-deny"   # in the scope's anchor: this host's own file of further paths, one a line
# the keys beside the wall, in the types the CLI's schema takes (probed on 2.1.358): a wrong one voids the whole file
# never `crossSessionInbound: "refuse"`, which drops a hail its sender reads as held, nor DISABLE_TELEMETRY, which stops the
# feature flags a session started from afar needs
KEYS = {"remoteControlAtStartup": False}
ENV = dict.fromkeys(("DISABLE_ERROR_REPORTING", "DISABLE_BUG_COMMAND", "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY"), "1")
GIT_WAIT = 10   # seconds for each git call: past it, that member's fault
LOOK_WAIT = 10  # seconds for all the listed paths of a scope together, a Python's start among them
# the child that looks them up, a thread each so one that does not answer costs no other its answer
LOOK = """import json, os, sys, threading
def look(n, path):
    real = os.path.realpath(path)
    os.write(1, (json.dumps([n, real, os.path.lexists(real)]) + "\\n").encode())
for n, path in json.load(sys.stdin):
    threading.Thread(target=look, args=(n, path)).start()
"""
Exclude = Callable[[Path, bool, str], Optional[str]]   # `scopes`' exclude(path, dry, root)


class Fault(ValueError):
    """Why one member's file is left as it was, in words that name no path: `scopes` prints them."""


class Wall(NamedTuple):
    root: str         # the member's folder, by its real path
    deny: list[str]
    skipped: int      # entries that get no rule, so stay open


class Listed(NamedTuple):
    deny: list[str]
    bad: list[int]    # the lines, by number, that name no absolute path a rule can spell
    own: list[int]    # and that touch the scope's own: neither gets a rule
    gone: list[int]   # those of a rule on a path that is not there
    mute: list[int]   # those of one on a path that gave no answer, as spelt


class Synced(NamedTuple):
    did: str          # what `_replace` did
    typed: int = 0    # the `Edit(//…)` denies replaced in a file no wall was in
    outside: int = 0  # those gone that lay outside the projects folder: a line taken off the list, or a person's own
    kept: tuple[str, ...] = ()   # the names of KEYS and ENV the file sets otherwise, which stand


def spellable(path: str) -> bool:
    """Whether a rule can name PATH (or one name) as it stands: the CLI reads `*`, `?` and `[` as a pattern and misses a
    backslash (probed on 2.1.358); closing whitespace, a control character or bytes that are not UTF-8 were not shown."""
    if any(c in "*?[\\" or c < " " or "\x7f" <= c <= "\x9f" or "\ud800" <= c <= "\udfff" for c in path):
        return False
    return all(name == name.rstrip() for name in path.split("/"))


def _under(path: str, tops: set[str]) -> bool:
    return any((path + "/").startswith(top + "/") for top in tops)


def _read(path: str) -> str | None:
    """What a file of git's own says, or None where there is no such file. One that gives no answer raises."""
    try:
        with open(path, "rb") as f:
            text = os.fsdecode(f.read()).rstrip("\n")
    except (FileNotFoundError, NotADirectoryError):
        return None
    if not text:
        raise ValueError("an empty file in a git folder")
    return text


def _git_dir(top: str) -> str | None:
    """TOP's `.git`, or the folder a `.git` file names (a worktree's, a submodule's); None where TOP has none."""
    git = os.path.join(top, ".git")
    try:
        os.lstat(git)
    except (FileNotFoundError, NotADirectoryError):
        return None
    if os.path.isdir(git):
        return git
    word, _, at = (_read(git) or "").partition("gitdir: ")
    if word or not at:
        raise ValueError("a .git that names no git dir")
    return os.path.join(top, at)


def _meets(path: str, tops: set[str]) -> bool:
    """Whether PATH is, lies in or holds one of TOPS."""
    return _under(path, tops) or any(_under(top, {path}) for top in tops)


def _worktrees(git: str, base: str, root: str, lines: set[str]) -> list[str]:
    """The linked worktrees, by real path, of the repository of git dir GIT that a rule turns on: below BASE or met by one
    of LINES, the listed paths without case, never BASE itself, and outside the member's ROOT. Not the main checkout,
    which is refused. A record whose folder is gone, or points back at another, is skipped. No answer raises: a wall
    without it could shut the scope's own."""
    out, git = [], os.path.join(git, _read(os.path.join(git, "commondir")) or "")
    for name in os.listdir(os.path.join(git, "worktrees")) if "worktrees" in os.listdir(git) else ():
        record = os.path.join(git, "worktrees", name)
        at = _read(os.path.join(record, "gitdir"))
        if at is None:   # half made, or a stray file
            continue
        if not at.endswith("/.git"):
            raise ValueError("a worktree's record that is cut short")
        tree = os.path.realpath(os.path.dirname(os.path.join(record, at)))
        low = common._fold(tree)
        if low == common._fold(base) or _under(low, {common._fold(root)}) \
                or not (_under(low, {common._fold(base)}) or _meets(low, lines)):
            continue
        back = _git_dir(tree)
        if back and common._fold(os.path.realpath(back)) == common._fold(os.path.realpath(record)):
            out.append(tree)
    return out


def _walk(folder: str, own: set[str], folded: set[str], deny: list[str]) -> int:
    """Add to DENY a rule for each entry of FOLDER (a real path) that neither is, holds nor lies in one of OWN, walking
    into one that holds one -> how many got none. FOLDED is OWN without case, as the CLI compares. A link is never
    followed: a rule on it reaches its target, and the target may sit on a mount that does not answer."""
    skipped = 0
    with os.scandir(folder) as it:
        entries = sorted(it, key=lambda e: e.name)
    for e in entries:
        path = os.path.join(folder, e.name)
        low = common._fold(path)
        if _under(path, own):
            continue
        if e.is_symlink() or not spellable(path) or _under(low, folded):
            skipped += 1
        elif not any(top.startswith(low + "/") for top in folded):
            deny.append(f"Edit(/{path})")
        else:   # a file here is named as a folder that holds an own path, but for case
            skipped += _walk(path, own, folded, deny) if e.is_dir(follow_symlinks=False) else 1
    return skipped


def _own(scope: Mapping[str, Any], repos: Mapping[str, Any], base: str, lines: set[str]) -> tuple[dict[str, str], set[str]]:
    """({member: its folder} for each with a checkout under BASE; every own path of SCOPE a rule may turn on, LINES' too)."""
    roots: dict[str, str] = {}
    own: set[str] = set()
    for key in common.scope_members(scope, repos):
        root = os.path.join(base, key)
        paths = [root, os.path.join(base, "transcripts", key.rsplit("/", 1)[-1])]
        git = _git_dir(root)
        if git:
            roots[key] = os.path.realpath(root)
            paths += _worktrees(git, base, roots[key], lines)
        own.update(form for p in paths for form in (p, os.path.realpath(p)))   # as named, too: a member may be a link
    return roots, own


def list_held(root: str) -> tuple[bytes | None, int]:
    """(what the list of the anchor at ROOT, a real path, holds, None where there is none; its mode). A link raises: it may
    lead to another scope's list, or to a share that is away, which must not read as no list."""
    if os.path.islink(os.path.join(root, os.path.dirname(LIST))):
        raise Fault("its folder is a link")
    return _held(os.path.join(root, LIST), "it")


def _line(line: bytes) -> str | None:
    """The path one line of the list names, or None where it names none a rule can spell, one with a `..` among them: its
    text does not say where that leads past a link. `~/` is the login's home as the system has it: a session may run
    under another HOME, and no rule comes from the environment."""
    try:
        path = line.decode("utf-8")
        if path.startswith("~/"):
            path = pwd.getpwuid(os.getuid()).pw_dir + path[1:]
    except (UnicodeDecodeError, KeyError):
        return None
    if not path.startswith("/") or not spellable(path) or ".." in path.split("/"):
        return None
    return os.path.normpath("/" + path.lstrip("/"))


def look(paths: Mapping[int, str]) -> dict[int, tuple[str, bool]]:
    """{n: (the real path, whether it is there)} for each of PATHS that answers in LOOK_WAIT seconds. Looked up in a child:
    one on a mount that is away sleeps in the kernel, where no signal or timeout ends it, and the caller holds the lock
    of every write on this host. Past the bound the child is killed and left, never waited for (keel's `bounded_call`)."""
    if not paths:
        return {}
    try:
        child = subprocess.Popen([sys.executable, "-c", LOOK], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, cwd="/")
    except OSError:
        return {}
    try:
        said = child.communicate(json.dumps(list(paths.items())).encode(), timeout=LOOK_WAIT)[0]
    except subprocess.TimeoutExpired as e:
        child.kill()
        child.stdout.close()
        said = e.output or b""
    return {n: (real, there) for n, real, there in map(json.loads, said.split(b"\n")[:-1])}


def listed(scope: Mapping[str, Any], repos: Mapping[str, Any], base: str, raw: bytes) -> Listed:
    """What RAW, the list of SCOPE's anchor, adds to each member's wall. A line that is blank or starts with `#` is none;
    any other is a path whole, so a bad one costs itself alone. A rule is on the real path, as it holds through a link too
    (probed). BASE: the projects folder, by its real path."""
    paths = {n: _line(line) for n, line in enumerate(raw.split(b"\n"), 1) if line.strip() and not line.lstrip().startswith(b"#")}
    seen = look({n: path for n, path in paths.items() if path})
    paths.update({n: real if spellable(real) else None for n, (real, _) in seen.items()})
    folds = {n: common._fold(path).rstrip("/") for n, path in paths.items() if path}
    own = {common._fold(p) for p in _own(scope, repos, base, set(folds.values()))[1]}
    shut = [n for n, low in folds.items() if not _meets(low, own)]
    return Listed(list(dict.fromkeys(f"Edit(/{paths[n]})" for n in shut)), [n for n, path in paths.items() if not path],
                  [n for n in folds if n not in shut], [n for n in shut if n in seen and not seen[n][1]],
                  [n for n in shut if n not in seen])


def rules(scope: Mapping[str, Any], repos: Mapping[str, Any], base: str | os.PathLike[str],
          extra: Sequence[str] = ()) -> dict[str, Wall]:
    """{member: its wall} for each member of SCOPE with a checkout under BASE, the projects folder. The scope's members
    share one wall, EXTRA (what its list adds) at the end, but for the last rule, a file's deny on itself: the mark that
    it holds one. Another member's file gets none (R2): it lies in the scope's own. A folder or a `.git` that does not
    read raises OSError or ValueError, for the whole scope: half a listing is no wall."""
    base = os.path.realpath(base)
    roots, own = _own(scope, repos, base, set())
    if not roots:
        return {}
    deny: list[str] = []
    skipped = _walk(base, own, {common._fold(p) for p in own}, deny)
    deny += [rule for rule in extra if rule not in deny]
    walls = {}
    for key, root in roots.items():
        mark = os.path.join(root, RULES)
        ok = spellable(mark)
        walls[key] = Wall(root, deny + [f"Edit(/{mark})"] * ok, skipped + (not ok))
    return walls


def _walls(rule: Any) -> bool:
    return isinstance(rule, str) and rule.startswith("Edit(//") and rule.endswith(")")


def _mine(rule: str, root: str) -> bool:
    """Whether RULE, an `Edit(//…)` deny in the rules file of the checkout at ROOT, is a person's own: one strictly inside
    ROOT, where the wall writes its mark alone. It stands: all it can do is refuse more, in that checkout."""
    low = common._fold(rule[len("Edit(/"):-1])
    return low.startswith(common._fold(root) + "/") and low != common._fold(f"{root}/{RULES}")


def _keyed(doc: Mapping[str, Any]) -> bool:
    """Whether the names of all of KEYS and ENV stand in DOC."""
    return KEYS.keys() <= doc.keys() and ENV.keys() <= doc.get("env", {}).keys()


def _with(doc: Mapping[str, Any], deny: Sequence[str]) -> dict[str, Any]:
    """DOC, a rules file's content, with DENY in place of every `Edit(//…)` deny it holds, whoever wrote it. ValueError
    where a part has a shape the CLI would drop the whole file for."""
    perms = doc.get("permissions", {}) if isinstance(doc, dict) else None
    have = perms.get("deny", []) if isinstance(perms, dict) else None
    if not isinstance(have, list) or not isinstance(doc.get("env", {}), dict) \
            or not all(isinstance(doc.get(k, v), type(v)) for k, v in KEYS.items()):
        raise ValueError("permissions.deny is no list, env no object, or a switch no true or false")
    return {**doc, "permissions": {**perms, "deny": [r for r in have if not _walls(r)] + list(deny)}}


def merge(doc: Mapping[str, Any], deny: Sequence[str]) -> dict[str, Any]:
    """DOC with DENY as its wall and KEYS and ENV beside it; every other key and entry, and one of those set otherwise, as
    found."""
    def beside(have: Mapping[str, Any], ours: Mapping[str, Any]) -> dict[str, Any]:
        return {**have, **{k: v for k, v in ours.items() if k not in have}}
    new = beside(_with(doc, deny), KEYS)
    return {**new, "env": beside(new.get("env", {}), ENV)}


def _differ(have: Mapping[str, Any], ours: Mapping[str, Any]) -> list[str]:
    """The names of OURS that HAVE sets to something else, by type too: to Python 0 is False."""
    return [k for k, v in ours.items() if k in have and (type(have[k]), have[k]) != (type(v), v)]


def bare(doc: Mapping[str, Any]) -> dict[str, Any]:
    """DOC without its wall, and without each of KEYS and ENV that holds the wall's own value."""
    def rest(have: Mapping[str, Any], ours: Mapping[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in have.items() if k not in ours or k in _differ(have, ours)}
    new = rest(_with(doc, ()), KEYS)
    return {**new, "env": rest(new["env"], ENV)} if "env" in new else new


def _marks(root: str, base: str) -> tuple[str, str]:
    """(the mark of the member at ROOT; how the mark it bore in another projects folder than BASE ends)."""
    return f"Edit(/{root}/{RULES})", f"/{os.path.relpath(root, base)}/{RULES})"


def _typed(had: Sequence[str], deny: Sequence[str], root: str, base: str) -> tuple[int, int]:
    """(how many of HAD, `_edited`'s denies, no wall wrote: all, where none is its mark, a deny on a rules file, and
    ROOT is one a mark can spell; else 0 and how many DENY has not that lie outside BASE and the projects folder a mark
    was made in: nothing tells a line taken off the list from a person's own)."""
    paths = {r: r[len("Edit(/"):-1] for r in had}
    if not any(p.endswith(f"/{RULES}") for p in paths.values()) and spellable(root):
        return len(had), 0
    own = _marks(root, base)[1][:-1]   # the mark less this is that folder, where the checkouts moved since
    tops = {common._fold(t) for t in (base, *(p[:-len(own)] for p in paths.values() if p.endswith(own)))}
    return 0, sum(r not in deny and not _under(common._fold(p), tops) for r, p in paths.items())


def _no_number(word: str) -> None:
    raise ValueError(f"{word} is no JSON")   # Python reads NaN and Infinity; the CLI drops the whole file


def _edited(raw: bytes | None, make: Callable[[Any], dict[str, Any]],
            root: str) -> tuple[bytes | None, dict[str, Any], list[str]]:
    """(the bytes of what MAKE makes of the file that holds RAW, `_mine`'s denies kept, or None where RAW is that already;
    what RAW holds; its other `Edit(//…)` denies). An empty file is one with nothing to keep."""
    try:
        doc = json.loads(raw.decode("utf-8"), parse_constant=_no_number) if raw and raw.strip() else {}
        new = make(doc)
        had = [r for r in doc.get("permissions", {}).get("deny", []) if _walls(r)]
        # keys without this checkout's mark: a wall made elsewhere, whose rules may lie below ROOT since a move, so none is
        # told from a person's; but no wall ever has one below a name no rule spells, nor a mark there
        mark = common._fold(f"Edit(/{root}/{RULES})")
        own = not _keyed(doc) or not spellable(root) or any(common._fold(r) == mark for r in had)
        mine = [r for r in had if own and _mine(r, root)]
        new["permissions"]["deny"][:0] = mine   # first, so a second run finds them where it would put them
        had = [r for r in had if r not in mine]
        if new == doc:
            return None, doc, had
        return (json.dumps(new, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8"), doc, had
    except (ValueError, RecursionError):
        raise Fault("its rules file is no JSON of a shape Claude Code reads") from None


def _merged(raw: bytes | None, deny: Sequence[str], root: str,
            base: str) -> tuple[bytes | None, tuple[int, int, tuple[str, ...]]]:
    """(the bytes the file should hold, or None where it holds them; `_typed`'s counts of what goes, and Synced.kept)."""
    data, doc, had = _edited(raw, lambda doc: merge(doc, deny), root)
    kept = (*_differ(doc, KEYS), *(f"env {name}" for name in _differ(doc.get("env", {}), ENV)))
    return data, (*((0, 0) if data is None else _typed(had, deny, root, base)), kept)


def _stripped(raw: bytes | None, root: str, base: str) -> tuple[bytes | None, tuple[str, int]]:
    """(what is left of the file without its wall, or None where the mark of the checkout at ROOT, here or in another
    projects folder, and the names of all the wall's keys do not both say it holds one; (`strip`'s word for a wall that may
    stand there, how many denies go or are left)). The mark alone may be typed by hand. A deny on any other rules file is a
    person's own, but where the keys stand beside it: then it is the mark this checkout bore under another name. A file
    that does not read is a fault only where the mark's text is in it."""
    mark, moved = _marks(root, base)
    try:
        data, doc, had = _edited(raw, bare, root)
    except Fault:
        if spellable(mark) and any(json.dumps(m, ensure_ascii=False)[1:-1].encode() in (raw or b"") for m in (mark, moved)):
            raise
        return None, ("", 0)
    keys = _keyed(doc)
    if any(r == mark or r.endswith(moved) for r in had):
        return (data, ("", len(had))) if keys else (None, ("keyless", len(had)))
    renamed = keys and any(r.endswith(f"/{RULES})") for r in had)
    return None, ("unmarked", len(had)) if renamed or not spellable(mark) else ("", 0)


def _held(path: str, what: str = "its rules file") -> tuple[bytes | None, int]:
    """(what the file at PATH holds, None where there is none; its mode, or a new one's). WHAT: its name in a Fault."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None, 0o600
    if not stat.S_ISREG(st.st_mode):
        raise Fault(f"{what} is a link or no plain file")
    with open(path, "rb") as f:
        return f.read(), stat.S_IMODE(st.st_mode)


def _git(root: str, *args: str, ok: tuple[int, ...] = (0,), said: bytes = b"") -> list[str]:
    """git's NUL-ended answer in the checkout at ROOT, never one from a repo above it or one the environment names. Any
    exit but OK, or none in time, is no answer and raises: read as "no", it would write over a tracked file."""
    env = {**common._git_clean_env(), "GIT_CEILING_DIRECTORIES": os.path.dirname(root)}
    try:
        r = subprocess.run(["git", "-C", root, *args], input=said, capture_output=True, timeout=GIT_WAIT, env=env)
    except (OSError, subprocess.SubprocessError):
        raise Fault("git gave no answer") from None
    if r.returncode not in ok:
        raise Fault("git gave no answer")
    return os.fsdecode(r.stdout).split("\0")[:-1]


def _seen(root: str, names: Sequence[str], what: str) -> list[str]:
    """Those of NAMES, paths below ROOT, git does not ignore. A `!` pattern of a `.gitignore` raises: it beats
    `.git/info/exclude`, where one of the login's own ignore file (named by a whole path) does not."""
    said = _git(root, "check-ignore", "--stdin", "-z", "-v", "-n", ok=(0, 1), said=os.fsencode("\0".join(names) + "\0"))
    rows = list(zip(said[::4], said[2::4], said[3::4]))   # source, line, pattern, path; the first three empty for no match
    if [name for _, _, name in rows] != list(names):
        raise Fault("git gave no answer")
    if any(pat.startswith("!") and os.path.basename(src) == ".gitignore" and not os.path.isabs(src) for src, pat, _ in rows):
        raise Fault(f"a .gitignore un-ignores {what}")
    return [name for _, pat, name in rows if not pat or pat.startswith("!")]


def _keep_out(root: str, names: Sequence[str], what: str, dry: bool, exclude: Exclude) -> None:
    """Have git ignore each of NAMES, or raise in words that call them WHAT. EXCLUDE's word is not taken for it: it reads
    no answer as ignored. Tracked is asked without case, as a Mac's disk opens a tracked `.Claude` for `.claude`."""
    if _git(root, "ls-files", "-z", "--", *(f":(literal,icase){name}" for name in names)):
        raise Fault(f"{what} is tracked in git")
    said = [exclude(Path(root, name), dry, root) for name in _seen(root, names, what)]
    if not all((line or "").startswith("would exclude ") for line in said) if dry else said and _seen(root, names, what):
        raise Fault(f"git would still see {what} after .git/info/exclude")


def sync(root: str, deny: Sequence[str], dry: bool, exclude: Exclude, base: str, lister: bool = False) -> Synced:
    """Bring the rules file of the member at ROOT, a real path, to DENY, once the list is out of git's sight where the member
    holds the scope's (LISTER). BASE: the projects folder, by its real path."""
    if lister:
        _keep_out(root, [LIST], "its edit-deny list", dry, exclude)
    did, gone = _replace(root, lambda raw: _merged(raw, deny, root, base), dry, exclude)
    return Synced(did, *(gone or ()))


def strip(root: str, dry: bool, exclude: Exclude, base: str) -> tuple[str, int]:
    """Take the wall out of the rules file of the checkout at ROOT, a real path, which no confidential scope takes ->
    (what `_replace` did, "" where it holds none; how many denies that took), or how many `Edit(//…)` denies are left after
    "unmarked", where it bears no mark of its own, or "keyless", where the wall's keys are not all beside the mark: nothing
    tells a wall's from a person's. BASE: the projects folder, by its
    real path. A file that shows no wall is an owner's own: a link is read through, git is not asked, and nothing about it
    is a fault, not even that it cannot be read."""
    path = os.path.join(root, RULES)
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return "", 0
        with open(path, "rb") as f:
            data, (why, n) = _stripped(f.read(), root, base)
    except OSError:
        return "", 0
    if data is None:
        return (why if n else ""), n
    did, gone = _replace(root, lambda raw: _stripped(raw, root, base), dry, exclude)
    return did, gone[1] if gone else 0


def _replace(root: str, edit: Callable[[Optional[bytes]], tuple[bytes | None, Any]], dry: bool,
             exclude: Exclude) -> tuple[str, Any]:
    """Put what EDIT makes of the rules file at ROOT in its place -> ("wrote", "would write" for DRY, "" where EDIT gives
    None, or "left" where it was saved twice meanwhile; what EDIT says went, None for "left"). A Fault or an OSError leaves
    it as it was. DRY makes nothing and faults where a run would, bar the write itself."""
    top = os.path.join(root, os.path.dirname(RULES))
    folder = os.path.realpath(top)
    if not _under(folder, {root}):
        raise Fault(".claude leads out of the checkout")
    if os.path.lexists(top) and not os.path.isdir(folder):
        raise Fault(".claude is no folder")
    if folder != root and os.path.lexists(os.path.join(folder, ".git")):
        raise Fault(".claude is a repository of its own")   # its git judges the file, not the member's
    path = os.path.join(folder, os.path.basename(RULES))
    tmp = path + ".tmp"   # one fixed name: writers hold one lock, so a file there is a killed run's
    held = _held(path)
    _keep_out(root, [os.path.relpath(p, root) for p in (path, tmp)], "its rules file or the .tmp beside it", dry, exclude)
    for _ in range(2):   # Claude Code saves the file too: what it saved since the read is merged once more, never lost
        data, gone = edit(held[0])
        if data is None or dry:
            return ("" if data is None else "would write"), gone
        os.makedirs(folder, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)   # and made anew: a link there is not written through, and an old mode is not kept
        try:
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                os.fchmod(f.fileno(), held[1])   # whatever the umask
                f.write(data)
            was, held = held, _held(path)
            if held == was:
                os.replace(tmp, path)
                return "wrote", gone
        finally:
            with contextlib.suppress(OSError):
                os.unlink(tmp)   # gone already where it took the file's place
    return "left", None
