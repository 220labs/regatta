"""The NAS root, whose paths the hooks judge by their text and never look up.

On 2026-10-11 one wedged autofs share under the NAS root left every lookup into it asleep in the kernel,
uninterruptible, until a reboot. lighthouse's secrets_guard `realpath`ed each path a Bash command named, so its
PreToolUse hook slept there too, and the session waited on its hook for hours (the home repo's NAS-hang
record of 2026-10-11, its D1 A). So a path under the root is judged by its text alone, in
secrets_guard and in wharf's checkpoint: no stat, realpath, glob or git touches it. That holds for the path as
typed, once `..` is folded, and at each step a lookup would take on the way: realpath walks a path's parts
in order, so `<root>/<share>/../../x` and `<home>/x/../<root's name>/<share>/../../y` both pass through the share
and are never looked up, though neither ends under the root. fold() gives the text a hook may look up for such a
path: each passage through the root cut out and every part outside it kept as typed, since a fold of the whole text
drops a `..` after a link (`<root>/a/../../u/link/../f` read as `/u/f`, where realpath takes the link first).

walk() is the one spelling the hooks move to, lighthouse's first, then wharf's checkpoint (docs/vendor-nas-write-guard-redo-2026-12-24.md): a
realpath that stops at the root, land() where a path ends by it. It reads each link outside the root itself, never the root's own name or anything
below, so every spelling that leads there (a link above the root or elsewhere, a `..` after a link) ends in one text.

The root is the config dir's `lighthouse/nas`, publish's NAS mount: a file whose first line is the path (a
leading `~` the home folder), or a link to the folder, whose target is read and never followed. No key means no
root, and every path is looked up as before. A root that is relative, `/`, the home folder or above it is
dropped, since it would put every path the hooks judge out of reach. Other spellings of the same folder (its
form under the system's data volume, another case on a case-insensitive disk, another user's home, a link
elsewhere that points into it, a glob whose wildcard matches the root's name) are not seen by under() and fold():
secrets_guard's time budget bounds those. walk() sees the links, not the others.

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
    look, text, looped = _steps(path)
    if look is None or looped:
        return text, _inside(text, _spelled_roots())
    return os.path.realpath(look), False


def _steps(path: "str | os.PathLike", again: int = 8, past: bool = False) -> "tuple[str | None, str, bool]":
    """walk()'s two texts, and whether what is left of the path stands past a link loop. From Python 3.13 on realpath reads
    links past a loop: `past` walks the text that way, to see whether it meets the root. `again`: how many more loops
    folded out by a `..` are walked anew."""
    rs = _spelled_roots()
    raw = os.fspath(path) if path else ""
    p = os.path.expanduser(raw)
    if not rs or not p.startswith(os.sep):
        return raw, p, False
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
            return _steps(cur, again - 1)
        return (cur if _clear(cur) else None), cur, True
    if past:
        return (None if inside or cut else raw), cur, False
    if inside or cut is None:
        return (None if inside else raw), cur, False
    rest, pending = [], cut[1]
    while pending:
        part, pending = pending
        rest += [] if isinstance(part, tuple) else [part]
    return os.path.join(cut[0], *rest, *parts[cut[2]:]), cur, False


def _inside(cur: str, rs: list) -> bool:
    return any(cur == r or cur.startswith(r + os.sep) for r in rs)


def _spelled(real: str, rs: list, resolve) -> str:
    """`real`, a resolved path, in the root's own spelling where it lies at or below the root's parent as resolved
    (a root under a folder the system reaches through a link, as a Mac's temp folders), so the walk sees a passage it
    really takes. The root's parent lies outside the root, so resolving it never walks the share."""
    for r in rs:
        parent = os.path.dirname(r)
        try:
            rp = resolve(parent)
        except (OSError, ValueError, RuntimeError):
            continue
        if rp != parent and (real == rp or real.startswith(rp.rstrip(os.sep) + os.sep)):
            return parent + real[len(rp):]
    return real


def _walk(path: "str | os.PathLike", resolve=None) -> "tuple[bool, list, bool, str]":
    """Walk the path's parts as realpath takes them, `..` folded as it comes: (whether a step reached the NAS root,
    the parts outside every passage through it as typed, whether the walk ends under it, the text walked). A
    passage starts at the part that enters the root and ends at the `..` that leaves it; it leaves from the root's
    parent and comes back there (only a part named like the root enters it from its parent, only a `..` from the
    root itself leaves), so cutting it moves the walk nowhere. With `resolve`, a part that enters the root after
    a `..` in the kept text is taken only once that text is resolved: a link before the `..` may land it
    elsewhere (`<parent>/u/link/../../<root's name>`), so the walk goes on from where the text really is."""
    rs = roots()
    p = os.path.expanduser(str(path)) if path else ""
    if not rs or not p.startswith(os.sep):
        return False, [], False, p
    parts = [x for x in p.split(os.sep) if x not in ("", ".")]
    cur, kept, reached, inside = os.sep, [], False, False
    for i, part in enumerate(parts):
        nxt = os.path.dirname(cur) if part == ".." else os.path.join(cur, part)
        now = _inside(nxt, rs)
        if now and not inside and resolve is not None and ".." in kept:
            try:   # the kept text lies outside the root by its text: no passage of it walks the share
                real = _spelled(resolve(os.sep + os.sep.join(kept)), rs, resolve)
            except (OSError, ValueError, RuntimeError):
                real = None
            if real is not None:   # resolved: no `..` left before this part, so the next walk resolves later text only
                return _walk(os.path.join(real, *parts[i:]), resolve)
        cur, was, inside = nxt, inside, now
        reached = reached or inside
        if not was and not inside:
            kept.append(part)
    return reached, kept, inside, p


def under(path: "str | os.PathLike") -> bool:
    """True when the path's text reaches the NAS root: at any step of a walk through its parts as realpath takes
    them, `..` folded as it comes, so as typed, folded, and passing through on the way. A relative path never
    does: the caller joins it to its folder first."""
    return _walk(path)[0]


def fold(path: "str | os.PathLike", resolve=None) -> "str | None":
    """The text a hook may look up for `path`: each passage through the NAS root cut out and every part outside the
    root kept as typed, so a link before, between or after the passages still resolves as realpath takes it
    (`<root>/a/../../u/link/../f` is `/u/link/../f`, never `/u/f`, which a fold of the whole text gives). The path
    itself, home expanded, where it never reaches the root; None where it ends under the root, judged by its text
    alone. Inside a passage nothing is looked up, so a link there is not followed. `resolve` (the hooks pass
    os.path.realpath; this module looks nothing up by itself) settles a `..` after a link before the root, which
    the text alone would read as entering it (`<parent>/u/link/../../<root's name>/f`): that part is resolved
    first, and the rest walked from where it lands."""
    reached, kept, inside, text = _walk(path, resolve)
    if not reached:
        return text
    return None if inside else os.sep + os.sep.join(kept)
