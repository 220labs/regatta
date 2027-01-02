"""Main's reading of the NAS root as it stood before nolookup.walk, frozen here as a core of its own: `under` and `fold`
find the root by the key's text alone. The callers' generated cases put this file in the core's place
(modules/regatta/hooks/nolookup.py of a scratch tree) for the answers a refusal must not be lost against, and for the
hooks' road on a core without the walk (docs/vendor-nas-write-guard-redo-2026-12-24.md, R9 and R10). Never edited with the
core: a comparison with the core's own wrappers would be the walk against itself."""
import os

_ROOTS = None


def config_dir() -> str:
    return os.path.expanduser(os.environ.get("REGATTA_CONFIG") or os.path.join("~", ".config", "regatta"))


def _key_text(key: str) -> str:
    try:
        if os.path.islink(key):
            target = os.readlink(key)
            return target if os.path.isabs(target) else os.path.join(os.path.dirname(key), target)
        with open(key, encoding="utf-8-sig") as f:
            return next((l.strip() for l in f if l.strip()), "")
    except (OSError, UnicodeDecodeError, ValueError):
        return ""


def roots() -> list:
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
    return _walk(path)[0]


def fold(path: "str | os.PathLike", resolve=None) -> "str | None":
    reached, kept, inside, text = _walk(path, resolve)
    if not reached:
        return text
    return None if inside else os.sep + os.sep.join(kept)
