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

The root is the config dir's `lighthouse/nas`, publish's NAS mount: a file whose first line is the path (a
leading `~` the home folder), or a link to the folder, whose target is read and never followed. No key means no
root, and every path is looked up as before. A root that is relative, `/`, the home folder or above it is
dropped, since it would put every path the hooks judge out of reach. Other spellings of the same folder (its
form under the system's data volume, another case on a case-insensitive disk, another user's home, a link
elsewhere that points into it, a glob whose wildcard matches the root's name) are not seen here: secrets_guard's
time budget bounds those.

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
