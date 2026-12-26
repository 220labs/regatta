"""Where sync.py's indicator writes the launched claude/* branches: VS Code's `git.branchProtection`.

A repo with a git-ignored `<repo>.code-workspace` of its own gets the list there, any other repo in its
`.vscode/settings.json`. The setting is resource-scoped: a folder's list hides a window's whole list, in every
window that holds the folder. So beside a window file, a folder file that stands is kept current too (the owner's
D1-B; docs/sync-lock-target-move-redo-2026-12-23.md), where git ignores it and does not track it. Any other is
never written: one git sees would hold main or be committed. Where nothing stands at the path and a lock is live, the
file is made, once git ignores it by the `info/exclude` line (`make`). None is deleted beside a window file: with no
lock left it stays, as `{}`, for the next lock.

Beside a window file a name in either list is the hook's when the last record names it, when this run finds it
live, or when it has the dated shape of a launched branch. So a lost record, or a run cut between two writes,
leaves no dead lock behind. Every other entry and setting is the owner's and stays. With no window file, only
the recorded names are the hook's, and the file is made, excluded and deleted as before.

Git overwrites an ignored file in silence once main tracks its path. So each session start first copies a folder file
that holds anything of the owner's into the git dir (`keep_settings`), and says where the copy is once they are gone.
"""
import contextlib
import fcntl
import hashlib
import json
import locale
import os
import re
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Iterator, List, NamedTuple, Optional, Set, Tuple

KEY = "git.branchProtection"
REL = ".vscode/settings.json"
COPY, TOLD = "folder-settings.json", "folder-settings.told.json"  # in <git dir>/claude: the owner's settings, and once named
EARLIER = "folder-settings.earlier-"  # and a hash: settings the copy took the place of
EARLIER_KEPT = 5
LOCK_WAIT = 3  # seconds for another start's pass over the copies, which takes a few git calls
HIDES = f"and its {KEY} hides the window's"
UNREAD = f"{REL} cannot be read"
DATED = re.compile(r"claude/[\w.-]+/\d{4}-\d\d-\d\d-[^\s*?\[\]{}()!]+")  # a launched branch's shape, never a glob
UNDATED = re.compile(r"claude/[^\s*?\[\]{}()!]+")  # what may be a lock name the record has dropped, never a glob
LINK_WAIT = 5  # seconds for a linked folder file's target, which may sit on a share that never answers
FAULTS = (OSError, ValueError, RecursionError, subprocess.SubprocessError)
Git = Callable[..., "subprocess.CompletedProcess[str]"]
Write = Callable[[Path, str], None]


class Written(NamedTuple):
    """One run's part of the indicator's record."""
    file: Optional[str]       # where the locks went; None when that file could not be written
    names: List[str]          # the hook's names, which the next run may remove
    created: bool             # the hook made the folder file of a repo with no window file
    problem: Optional[str]
    folder: Optional[str] = None  # the folder file, when it shows the live locks beside a window file
    stale: bool = False       # `problem` names a file that may be out of date, not a live lock known to be hidden


def settings_file(repo: Path, git: Git) -> Tuple[Optional[Path], Optional[str]]:
    """(path, None) — where the indicator writes `git.branchProtection` for this repo — or
    (None, why not). A git-ignored `<repo>.code-workspace` (the home repo regenerates one and keeps
    its `settings`) wins; else `.vscode/settings.json`, only while git does not track it: the
    hook never edits a committed file, and excludes this one so `main` stays clean."""
    ws = repo / f"{repo.name}.code-workspace"
    if ws.exists() and git(repo, "check-ignore", "-q", ws.name).returncode == 0:
        return ws, None
    if git(repo, "ls-files", "--error-unmatch", REL).returncode == 0:
        return None, f"{REL} is tracked"
    return repo / REL, None


def load(path: Path) -> Any:
    """The file's JSON, or None when it does not read as any."""
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError, RecursionError):
        return None


def read(path: Path) -> Optional[bytes]:
    try:
        return path.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None


def read_link(path: Path) -> Optional[bytes]:
    """The bytes behind a link, None when nothing is there or the link leads nowhere this login can follow; OSError when what
    is there cannot be read. A child reads them, left behind once LINK_WAIT is over: a read stuck on a dead share cannot be
    ended, and here it would hold the indicator's lock against every later run."""
    p = subprocess.Popen(["sh", "-c", '[ -e "$1" ] || exit 3; exec cat -- "$1"', "sh", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL)
    try:
        out = p.communicate(timeout=LINK_WAIT)[0]
    except subprocess.TimeoutExpired:
        p.kill()  # and no wait for it
        p.stdout.close()
        raise
    if p.returncode not in (0, 3):
        raise OSError(f"{path} cannot be read")
    return out if p.returncode == 0 else None


def dump(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def entries(settings: dict) -> list:
    listed = settings.get(KEY)
    return [listed] if isinstance(listed, str) else listed if isinstance(listed, list) else []


def owners(settings: dict, ours: Set[str]) -> list:
    """The list's entries that are not the hook's: neither in `ours` nor of the dated shape."""
    return [x for x in entries(settings) if not (isinstance(x, str) and (x in ours or DATED.fullmatch(x)))]


def theirs(raw: bytes, ours: Set[str]) -> bytes:
    """What the folder file's bytes hold that is not the hook's, in one spelling to compare; empty when nothing is."""
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get(KEY, []), (str, list)):
            left = owners(data, ours)
            data.pop(KEY, None)
            data.update({KEY: left} if left else {})
        return b"" if data == {} else json.dumps(data, sort_keys=True).encode()
    except (ValueError, RecursionError):
        return raw.replace(b"\r\n", b"\n").strip()  # no JSON: the text, whose line ends a checkout may change


def apart(raw: bytes, ours: Set[str]) -> bytes:
    """theirs, with every claude/<name> entry taken for a lock's: the record forgets an undated one as its lock goes."""
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        data = None
    listed = entries(data) if isinstance(data, dict) else []
    return theirs(raw, ours | {x for x in listed if isinstance(x, str) and UNDATED.fullmatch(x)})


def save(path: Path, raw: bytes) -> None:
    """Replace the file with these bytes in one step, for this login alone: the owner's settings may hold a secret."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)  # 0600 whatever the umask
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        os.replace(tmp, path)
    except OSError:
        os.unlink(tmp)
        raise


@contextlib.contextmanager
def copies(claude: Path) -> Iterator[bool]:
    """One start at a time reads and replaces the copies. A holder stuck past LOCK_WAIT, or a share with
    no locks, is not waited for: a copy made beside another beats none. False beside such a holder: then no copy is ended."""
    claude.mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as stack:
        until = time.monotonic() + LOCK_WAIT
        f, alone = None, True
        with contextlib.suppress(OSError):  # another login's file
            f = stack.enter_context(open(claude / "folder-settings.lock", "w"))
        while f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > until:
                    alone = False
                    break
                time.sleep(0.05)
            except OSError:
                break
        yield alone


def take(claude: Path, raw: bytes, ours: Set[str]) -> None:
    """Make `raw` the copy. Other settings it takes the place of stay beside it: git writes the file before its index says so,
    and a merge or checkout cut short leaves it there, where nothing tells it from the owner's."""
    old = claude / COPY
    try:
        kept = read(old)
    except PermissionError:  # another login's, or its mode was changed: moved aside unread, so that this one is made
        os.replace(old, claude / f"{EARLIER}{old.stat().st_mtime_ns:x}.json")
        kept = None
    if kept == raw:
        return
    if not kept or apart(kept, ours) in (b"", apart(raw, ours)):
        return save(claude / COPY, raw)
    set_aside(claude, kept, ours)
    save(claude / COPY, raw)


def set_aside(claude: Path, kept: bytes, ours: Set[str]) -> None:
    aside = claude / f"{EARLIER}{hashlib.sha256(apart(kept, ours)).hexdigest()[:12]}.json"  # the same settings, one file
    save(aside, kept)
    with contextlib.suppress(OSError):  # a fault here never costs the copy that comes next
        older = sorted((p for p in claude.glob(f"{EARLIER}*.json") if p != aside), key=lambda p: p.stat().st_mtime_ns, reverse=True)
        for old in older[EARLIER_KEPT - 1:]:  # never the one just written, whatever the clock says
            old.unlink()


def git_dir(repo: Path, git: Git) -> Path:
    """The folder of ours in the repo's common git dir, where the copies are."""
    claude = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()) / "claude"
    if not claude.is_absolute():
        raise OSError("git names no git dir")
    return claude


def keep_settings(repo: Path, record: str, git: Git, name_it: bool) -> List[str]:
    """Copy an ignored folder file that holds anything of the owner's into the git dir. With `name_it`, the note for a copy
    whose settings are no longer in the file (main tracks the path, the file is gone, or the hook's list alone is in it):
    it names a second file of the same bytes, and `named` ends the copy once the note is out. `record` is the indicator's, by
    its name there."""
    there = found(repo)[1]
    if not there and not name_it:
        return []
    claude = git_dir(repo, git)
    if not there and not (claude / COPY).is_file():
        return []
    with copies(claude) as alone:
        return judge(repo, claude, record, git, name_it and alone)


def found(repo: Path) -> Tuple[Optional[Path], bool]:
    """(the link on the way to the folder file, whether the file itself is there: a folder in its place is none). Never
    through a link: git replaces the link, not what it leads to."""
    path = repo / REL
    aside = path.parent if path.parent.is_symlink() else path if path.is_symlink() else None
    if aside:
        return aside, False
    try:
        return None, stat.S_ISREG(path.lstat().st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return None, False


def judge(repo: Path, claude: Path, record: str, git: Git, name_it: bool) -> List[str]:
    """keep_settings' pass, one start at a time. Another road may move main during it, and git writes the file before its
    index. So the file is read before git is asked and again after: bytes read once main tracks the path are main's, and
    where the two differ on a path git ignores or tracks, the first stay in a file too."""
    aside, there = found(repo)
    path = repo / REL

    def tracks() -> bool:
        spot = str((aside or path).relative_to(repo))  # a linked folder's lists any file main has in that folder, too
        return bool({spot, REL} & set(git(repo, "ls-files", spot).stdout.splitlines()))
    first = read(path) if there else None
    try:
        tracked = tracks()
        seen = git(repo, "check-ignore", "-q", REL).returncode if there else 1
        if seen not in (0, 1):
            raise OSError("git cannot say whether it is ignored")
        raw = read(path) if found(repo)[1] else None
        now = tracked or first != raw and tracks()
    except FAULTS:  # a link main brings in the folder's place, a git that does not answer
        if first and theirs(first, set()):
            set_aside(claude, first, set())
        raise
    last = load(claude / record)
    ours = set((last if isinstance(last, dict) else {}).get("names") or [])
    mine = theirs(raw, ours) if raw else b""
    if first != raw and tracked and first and theirs(first, ours):
        set_aside(claude, first, ours)  # main's last version, or the owner's when main came to track the path just now
    if first != raw and not tracked:  # main moved, or the owner's save is under way: no time to name anything
        if first and theirs(first, ours) and (now or seen == 0):
            take(claude, first, ours)
        if mine and seen == 0 and not now:
            take(claude, raw, ours)
        return []
    if mine and seen == 0:
        take(claude, raw, ours)
        return []
    kept = read(claude / COPY)
    if not name_it or kept is None or ((mine or aside) and not tracked and not tracks()):
        return []  # nothing to name; or in git's sight, which then never overwrites it, or a link of the owner's
    if not theirs(kept, ours):  # a lock name the record did not hold when it was copied
        (claude / COPY).unlink()
        return []
    lead = f"the settings last copied from {REL} are no longer in it"  # git's own, maybe, from a merge cut short
    if mine and apart(kept, ours) == apart(raw, ours):
        if not any(claude.glob(f"{EARLIER}*.json")):
            return []  # nothing is lost
        lead = f"the tracked {REL} holds the settings last copied from it"
    told = read(claude / TOLD)
    if told and apart(told, ours) != apart(kept, ours):
        set_aside(claude, told, ours)  # the owner may not have taken them back yet
    save(claude / TOLD, kept)
    beside = ", earlier ones beside it" if any(claude.glob(f"{EARLIER}*.json")) else ""
    return [f"{repo.name}: {lead}; a copy is in {claude / TOLD}{beside}"]


def named(repo: Path, git: Git, said: List[str]) -> None:
    """End the copy the notes in `said` name, now that they are out: a start that failed before then leaves it to the next, and
    one that took newer settings since is not what they name."""
    if any(TOLD in note for note in said):
        claude = git_dir(repo, git)
        if any(str(claude / TOLD) in note for note in said):
            with copies(claude) as alone:
                if alone and read(claude / COPY) == read(claude / TOLD):
                    (claude / COPY).unlink(missing_ok=True)


def lists(path: Path, names: List[str]) -> Optional[bool]:
    """Whether the list standing in the file holds every name; None when none stands there or the file cannot be read. Judged
    by its text, so one that is not plain JSON counts too."""
    try:
        raw = read_link(path) if path.parent.is_symlink() or path.is_symlink() else read(path)
    except (OSError, subprocess.SubprocessError):
        return None
    if raw is None or f'"{KEY}"'.encode() not in raw:
        return None
    return all(json.dumps(n, ensure_ascii=False).encode() in raw for n in names)


def swap(settings: dict, ours: Set[str], names: List[str]) -> bool:
    """Put the live names in the place of the hook's old ones; whether that changed the list."""
    wanted = owners(settings, ours | set(names)) + list(dict.fromkeys(names))  # one branch in two worktrees, once
    if wanted == entries(settings):
        return False
    if wanted:
        settings[KEY] = wanted
    else:
        settings.pop(KEY, None)
    return True


def update(repo: Path, ours: Set[str], names: List[str], created: bool, git: Git, exclude: Callable[[Path], bool],
           write: Write) -> Written:
    """Write the live `names` where this repo's locks go. `ours` are the last record's names; `git`, `exclude`
    and `write` are sync.py's own."""
    path, problem = settings_file(repo, git)
    if path is not None and path.suffix == ".code-workspace":
        return in_window(repo, path, ours, names, created, git, exclude, write)
    if path is not None and (names or ours):
        data = load(path) if path.exists() else {}
        if not isinstance(data, dict):
            path, problem = None, f"{path.name} is not plain JSON (comments?)"
        elif not exclude(repo):
            path, problem = None, f"{REL} is not ignored (a .gitignore un-ignores it?)"
        else:
            current = list(data.get(KEY) or [])
            wanted = list(dict.fromkeys([x for x in current if x not in ours] + names))
            if wanted != current:
                if wanted:
                    data[KEY] = wanted
                else:
                    data.pop(KEY, None)
                if not data and created:
                    path.unlink(missing_ok=True)
                    created = False
                else:
                    created = created or not path.exists()
                    write(path, dump(data))
    said = problem if (names or ours) else None
    return Written(str(path) if path else None, names if path else sorted(ours), created, said, stale=bool(said and not names))


def in_window(repo: Path, window: Path, ours: Set[str], names: List[str], created: bool, git: Git,
              exclude: Callable[[Path], bool], write: Write) -> Written:
    """The repo's own window file, then the folder file beside it, whether or not the first was written."""
    problem = fault = unwritten = None
    data = load(window)
    settings = data.setdefault("settings", {}) if isinstance(data, dict) else None
    if not isinstance(settings, dict):
        problem = f"{window.name} is not plain JSON (comments?), or its settings are no object"
    elif swap(settings, ours, names):
        try:
            write(window, dump(data))
        except FAULTS as e:
            problem = unwritten = f"{window.name} not written ({type(e).__name__})"
    shown, why = False, None
    try:
        shown, why = follow(repo, window, ours, names, git, exclude, write)
    except FAULTS as e:
        fault = f"{REL} not written ({type(e).__name__})"
    held = names
    if problem or fault:  # a file still holds the last names: the next run must know them as the hook's
        held = sorted(ours | set(names if shown or not problem else ()))
    # each file's own reason; the window's too when the folder shows the locks: a worktree listed as a folder reads the window's
    told = [fault, why, problem if names or ours else unwritten]
    said = "; ".join(x for x in told if x) or None
    hidden = False
    if said and names:  # judged by the list in effect as it stands, the folder's before the window's: it may hold the lock already
        listed = None if why == UNREAD else lists(repo / REL, names)
        hidden = not (lists(window, names) if listed is None else listed)
    return Written(None if problem else str(window), held, created, said, str(repo / REL) if shown else None, bool(said and not hidden))


def may_start(window: Path, ours: Set[str]) -> bool:
    """Whether the folder may get a list where it has none: only while the window file reads and its list holds no entry of
    the owner's, which the folder's would hide."""
    data = load(window)
    settings = data.get("settings", {}) if isinstance(data, dict) else None
    return isinstance(settings, dict) and not owners(settings, ours)


def make(repo: Path, git: Git, exclude: Callable[[Path], bool], write: Write) -> Optional[bytes]:
    """Make the folder file, as `{}`, where nothing stands at its path; its bytes, None where it may not be made. Git must
    ignore it first: one it sees would hold main."""
    path = repo / REL
    if os.path.lexists(path) or path.parent.is_symlink() or os.path.lexists(path.parent) and not path.parent.is_dir():
        return None
    if git(repo, "ls-files", "--error-unmatch", REL).returncode == 0 or not exclude(repo):
        return None  # tracked and deleted here, or a `!` rule un-ignores it
    if not os.path.lexists(path):  # one that came meanwhile is judged as it stands
        write(path, "{}\n")
    return None if path.is_symlink() else read(path)


def follow(repo: Path, window: Path, ours: Set[str], names: List[str], git: Git, exclude: Callable[[Path], bool],
           write: Write) -> Tuple[bool, Optional[str]]:
    """(whether the folder file shows the live locks, why not when its own list hides the window's). With a lock live, a
    missing file is made; a list is started only where `may_start` lets it."""
    path = repo / REL
    try:
        linked = path.parent.is_symlink() or path.is_symlink()  # the folder first: the file's own lstat goes through it
        if linked and not names:
            return False, None  # never written, nothing to hide: no reader is left behind on a dead share
        raw = read_link(path) if linked else read(path)
    except (OSError, subprocess.SubprocessError):
        return False, UNREAD if names else None
    if raw is None and names and may_start(window, ours | set(names)):
        raw = make(repo, git, exclude, write)
    if raw is None:
        return False, None
    for _ in range(3):
        barred = ("is tracked" if git(repo, "ls-files", "--error-unmatch", REL).returncode == 0
                  else "is a link" if linked
                  else "is not ignored by git" if git(repo, "check-ignore", "-q", REL).returncode else None)
        try:
            data = json.loads(raw.decode(locale.getpreferredencoding(False)))  # as `write` encodes: the bytes come back
        except (ValueError, RecursionError):
            data = None
        why = barred or (None if isinstance(data, dict) else "is not plain JSON (comments?)")
        if why:
            hidden = names and f'"{KEY}"'.encode() in raw
            return False, f"{REL} {why}, {HIDES}" if hidden else None
        if KEY not in data and not may_start(window, ours | set(names)):
            return False, None
        if not swap(data, ours, names):
            return bool(names), None
        now = read(path)
        if now == raw:
            write(path, dump(data))
            return bool(names), None
        if now is None:
            return False, None
        raw = now  # the owner saved it meanwhile, or main came to track it: take theirs and judge it again
        linked = path.parent.is_symlink() or path.is_symlink()
    raise BlockingIOError(f"{REL} keeps changing")
