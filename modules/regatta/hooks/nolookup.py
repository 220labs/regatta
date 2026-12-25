"""The NAS root, whose paths the hooks judge by their text and never look up.

On 2026-10-11 one wedged autofs share under the NAS root left every lookup into it asleep in the kernel,
uninterruptible, until a reboot. lighthouse's secrets_guard `realpath`ed each path a Bash command named, so its
PreToolUse hook slept there too, and the session waited on its hook for hours (the home repo's NAS-hang
record of 2026-10-11, its D1 A). So a path under the root is judged by its text alone, in
secrets_guard, in lighthouse's vendor_hook and in wharf's checkpoint: no stat, realpath, glob or git touches it.

walk() is how a hook knows: it takes the path's parts in order as realpath does, reading each part outside the root
as a link or taking it as it is, and stops reading at the part that reaches the root. From there the path is text
until a `..` leaves by the root's parent. So every spelling that leads to the root ends in one text (the root's
parent as resolved, then the root's own name, then what was typed below it): the key's own, a link above the root,
a link elsewhere that points into it, a `..` after a link. A hook compares that text on both sides, the path's and
the folder's, and looks up only what walk() hands it for that: the path as typed where it never meets the root, the
root's parent and what stood after the last passage where it only passes through. land() gives where a path ends by
it (its real path, or walk()'s text where a hook may not look it up) and whether that lies under the root.

The root is the config dir's `lighthouse/nas`, publish's NAS mount: a file whose first line is the path (a
leading `~` the home folder), or a link to the folder, whose target is read and never followed. No key means no
root, and every path is looked up as before. A root that is relative, `/`, the home folder or above it is
dropped, since it would put every path the hooks judge out of reach. Not seen here: the root's own name is never
read, so a root that is itself a link is known by its name alone; a link under the root is never followed; the
folder's form under the system's data volume, another case on a case-insensitive disk and a glob whose wildcard
matches the root's name are other spellings still, which secrets_guard's time budget bounds.

Stdlib only, nothing read at import. lighthouse's secrets_guard loads this file by its path, without the core's
common, because every tool call pays for what it imports.
"""
import os

_ROOTS = None


def config_dir() -> str:
    return os.path.expanduser(os.environ.get("REGATTA_CONFIG") or os.path.join("~", ".config", "regatta"))


def _key_text(key: str) -> str:
    """The key's path as written: a link's target (joined to the key's folder when relative), else the file's
    first non-blank line; "" when the key is absent or cannot be read."""
    try:
        if os.path.islink(key):
            target = os.readlink(key)
            return target if os.path.isabs(target) else os.path.join(os.path.dirname(key), target)
        with open(key, encoding="utf-8-sig") as f:
            return next((l.strip() for l in f if l.strip()), "")
    except (OSError, UnicodeDecodeError, ValueError):
        return ""


def roots() -> list:
    """[the NAS root, expanded and normalised], or [] when the key is absent or names no usable folder. Read
    once per process."""
    global _ROOTS
    if _ROOTS is None:
        text = _key_text(os.path.join(config_dir(), "lighthouse", "nas"))
        root = os.path.normpath(os.path.expanduser(text)) if text else ""
        home = os.path.normpath(os.path.expanduser("~"))
        usable = (os.path.isabs(root) and root != os.sep
                  and not (home == root or home.startswith(root.rstrip(os.sep) + os.sep)))
        _ROOTS = [root] if usable else []
    return _ROOTS


_SPELLED = None


def _real_root(root: str) -> str:
    """The root with its parent resolved and its own name kept: the one spelling walk() gives a path under it. The parent
    lies outside the root, so resolving it never walks the share, but where the key's parent is itself reached through
    the root (`<link to nas/..>/nas`): there the root's own name, and what that way passes below it, is looked up, once
    a process. Else that name is never looked up, so a root that is itself a link keeps its name."""
    parent = os.path.dirname(root)
    try:
        parent = os.path.realpath(parent)
    except (OSError, ValueError, RuntimeError):   # a damaged key: the spelling as written, never a guard that raises
        return root
    return os.path.join(parent, os.path.basename(root))


def _typed_root(root: str) -> str:
    """The key's own text for `root`, home expanded, its `..` unfolded: a `..` after a link leads where the kernel goes
    (`<link>/../nas`), which the text roots() folds does not say. Only a `<name>/..` at the end is folded, so the text
    ends in a name; `root` where none is left."""
    text = os.path.expanduser(_key_text(os.path.join(config_dir(), "lighthouse", "nas")))
    parts, up = [x for x in text.split(os.sep) if x not in ("", ".")], 0
    while parts and (up or parts[-1] == ".."):
        up += 1 if parts.pop() == ".." else -1
    return os.sep + os.sep.join(parts) if os.path.isabs(text) and parts else root


def _spelled_roots() -> list:
    """The roots as walk() meets them (_real_root), resolved once per process. One that is or holds the home folder is
    dropped here too: a link above the root, or one the home itself is reached by, hides that from roots()."""
    global _SPELLED
    if _SPELLED is None:
        _SPELLED = [_real_root(_typed_root(r)) for r in roots()]   # what the walk of the home stops at
        home = walk(os.path.expanduser("~"))[1] + os.sep
        _SPELLED = [r for r in _SPELLED if not home.startswith(r + os.sep)]
    return _SPELLED


def _clear(text: str) -> bool:
    """Whether a lookup of the text a link loop left stays off the root, and so does a second one on realpath's answer:
    up to Python 3.12 realpath gives the loop's rest folded and unread, which may be a link into the root."""
    for _ in range(4):
        if _steps(text, 0, True)[0] is None:
            return False
        try:
            was, text = text, os.path.realpath(text)
        except (OSError, ValueError, RuntimeError):   # nothing a caller's own realpath would answer
            return True
        if text == was:
            return True
    return True


def walk(path: "str | os.PathLike") -> "tuple[str | None, str]":
    """Walk the path's parts as realpath takes them, stopping at the NAS root: (the text a hook may look up, None where
    the path ends under the root; the text it is judged by).

    A part outside the root is read as a link (one readlink), a link's target walked in its place and `..` leaving the
    real folder. The part that reaches the root (its parent as resolved, then its own name) is never read, and from
    there the walk is text, `..` folded as it comes, until a `..` leaves by the root's parent; a link under the root is
    not followed. Each link is walked once and its end kept, so the time grows with the parts of the path and of the
    links it meets, however they nest.

    The text to look up is the path as given where it never meets the root (a `~` or a relative path too, which is the
    caller's to join), else the folder the last passage came out in and what stood after it, kept as typed (a wildcard,
    a link before its `..`); the folder's own name may hold a `[` or a `*`, so that text is a path, not a pattern to
    glob. A link that leads back to itself ends the reading of links: the rest is text, and that text is what may be
    looked up. It is None where that lookup would still meet the root, by the loop's own links or by one after it,
    or where a second lookup, on realpath's answer, would (_clear). land() tells such a None from a path under the root.
    Where a `..` folded the loop out, what is left is walked anew, since a shell's `cd` opens that.

    The key must name the mount or a folder above it: the key's parent is resolved, once a process, so with a key that
    names a folder below the mount every hook that walks looks the share up. Its parent must not be reached through the
    root either (_real_root). With no key nothing is walked: the second text is the path as typed, links unread."""
    return _steps(path)[:2]


def land(path: "str | os.PathLike") -> "tuple[str, bool]":
    """Where the path lands, and whether that lies under the NAS root: its real path, or walk()'s text where a hook may
    not look it up. Past a link loop the text too, never realpath's reading of what is left: that reads the loop's own
    rest again (`B -> B/x`), and up to Python 3.12 it can end at a link into the root, below which the caller's next
    lookup of the answer would go. A text off the root may still have no lookup (walk's None past a loop)."""
    look, text, looped = _steps(path)[:3]
    if look is None or looped:
        return text, _inside(text, _spelled_roots())
    return os.path.realpath(look), False


def _steps(path: "str | os.PathLike", again: int = 8, past: bool = False) -> "tuple[str | None, str, bool, bool]":
    """walk()'s two texts, whether what is left of the path stands past a link loop, and whether any step reached the NAS
    root. From Python 3.13 on realpath reads links past a loop: `past` walks the text that way, to see whether it meets
    the root. `again`: how many more loops folded out by a `..` are walked anew."""
    rs = _spelled_roots()
    raw = os.fspath(path) if path else ""
    p = os.path.expanduser(raw)
    if not rs or not p.startswith(os.sep):
        return raw, p, False, False
    parts = [x for x in p.split(os.sep) if x not in ("", ".")]
    cur, inside, i = os.sep, False, 0
    loop = ""        # the loop met: from there on every part is text
    pending = None   # what a link's target still holds, as (part, the rest): a passage keeps it without a copy
    ends = {}        # a link met: None while its target is walked, then (where it ends, under the root?, passed through?)
    exits, cut = 0, None   # the passages so far, and where the last one came out: (the folder, pending, i)
    # `past` ends where it meets the root: to read a part below a loop that passes it, the kernel would go there itself
    while (pending or i < len(parts)) and not (past and (inside or cut)):
        if pending:
            part, pending = pending
            if isinstance(part, tuple):   # a link's target is walked
                ends[part[0]] = cur, inside, exits > part[1]
                continue
        else:
            part, i = parts[i], i + 1
        if part == "..":
            left, cur = cur in rs, os.path.dirname(cur)
            if left:   # by the root's parent, where the text to look up starts again
                inside, exits, cut = False, exits + 1, (cur, pending, i)
            continue
        nxt = os.path.join(cur, part)
        if inside or nxt in rs:
            cur, inside = nxt, True
        elif len(nxt) < 4096 and nxt in ends and not loop:   # no kernel takes a longer text, so none is a link met
            if ends[nxt] is None:
                cur, loop = nxt, "" if past else nxt
                continue
            cur, inside, passed = ends[nxt]
            if passed:
                exits, cut = exits + 1, (cur, pending, i)
        else:
            try:
                target = None if loop or len(nxt) >= 4096 else os.readlink(nxt)
            except (OSError, ValueError):   # no link, nothing there, a folder that cannot be searched: the part as it is
                target = None
            if target is None:
                cur = nxt
                continue
            ends[nxt] = None
            cur = os.sep if target.startswith(os.sep) else cur
            pending = ((nxt, exits), pending)
            for x in reversed(target.split(os.sep)):
                if x not in ("", "."):
                    pending = x, pending
    if loop and not inside:
        if again and not (cur + os.sep).startswith(loop + os.sep):
            look, text, looped, met = _steps(cur, again - 1)
            return look, text, looped, bool(exits) or met
        ok = _clear(cur)
        return (cur if ok else None), cur, True, bool(exits) or not ok
    if past:
        return (None if inside or cut else raw), cur, False, bool(inside or cut)
    if inside or cut is None:
        return (None if inside else raw), cur, False, inside
    rest, pending = [], cut[1]
    while pending:
        part, pending = pending
        rest += [] if isinstance(part, tuple) else [part]
    return os.path.join(cut[0], *rest, *parts[cut[2]:]), cur, False, True


def _inside(cur: str, rs: list) -> bool:
    return any(cur == r or cur.startswith(r + os.sep) for r in rs)


def under(path: "str | os.PathLike") -> bool:
    """True when a step of the path's walk reaches the NAS root (walk). A relative path never does: the caller joins
    it to its folder first."""
    return _steps(path)[3]


def fold(path: "str | os.PathLike", resolve=None) -> "str | None":
    """The text a hook may look up for `path`, home expanded, None where it ends under the root (walk). `resolve` is an
    older caller's and unused: the walk reads its own links."""
    return walk(os.path.expanduser(path) if path else "")[0]
