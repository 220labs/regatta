"""Where sync.py's indicator writes the launched claude/* branches: VS Code's `git.branchProtection`.

A repo with a git-ignored `<repo>.code-workspace` of its own gets the list there, any other repo in its
`.vscode/settings.json`. The setting is resource-scoped: a folder's list hides a window's whole list, in every
window that holds the folder. So beside a window file, a folder file that stands is kept current too (the owner's
D1-B; docs/sync-lock-target-move-redo-2026-12-23.md), where git ignores it and does not track it. Any other is
never written: one git sees would hold main or be committed. Nothing here makes a folder file beside a window
file, hides one from git, or deletes one: with no lock left it stays, as `{}`, for the next lock.

Beside a window file a name in either list is the hook's when the last record names it, when this run finds it
live, or when it has the dated shape of a launched branch. So a lost record, or a run cut between two writes,
leaves no dead lock behind. Every other entry and setting is the owner's and stays. With no window file, only
the recorded names are the hook's, and the file is made, excluded and deleted as before.
"""
import json
import locale
import re
import subprocess
from pathlib import Path
from typing import Any, Callable, List, NamedTuple, Optional, Set, Tuple

KEY = "git.branchProtection"
REL = ".vscode/settings.json"
HIDES = f"and its {KEY} hides the window's"
UNREAD = f"{REL} cannot be read"
DATED = re.compile(r"claude/[\w.-]+/\d{4}-\d\d-\d\d-[^\s*?\[\]{}()!]+")  # a launched branch's shape, never a glob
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
        return in_window(repo, path, ours, names, created, git, write)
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
              write: Write) -> Written:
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
        shown, why = follow(repo, window, ours, names, git, write)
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


def follow(repo: Path, window: Path, ours: Set[str], names: List[str], git: Git,
           write: Write) -> Tuple[bool, Optional[str]]:
    """(whether the folder file shows the live locks, why not when its own list hides the window's). A list is
    started there only where the window file reads and holds no entry of the owner's, which it would hide."""
    path = repo / REL
    try:
        linked = path.parent.is_symlink() or path.is_symlink()  # the folder first: the file's own lstat goes through it
        if linked and not names:
            return False, None  # never written, nothing to hide: no reader is left behind on a dead share
        raw = read_link(path) if linked else read(path)
    except (OSError, subprocess.SubprocessError):
        return False, UNREAD if names else None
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
        if KEY not in data:
            beside = load(window)
            settings = beside.get("settings", {}) if isinstance(beside, dict) else None
            if not isinstance(settings, dict) or owners(settings, ours | set(names)):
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
