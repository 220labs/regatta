"""Where atlas's three knowledge-commit repos are, and the core when a script needs it. Stdlib, Python 3.9.

The **vault** holds the records written in place: the bulletin, auto-memory, inbox notes, dreams,
`log.md`. The **layer** holds what every session loads: rules, lessons, skills. Each is one value
file in the regatta config dir, `atlas/vault` and `atlas/layer`: the name callers pass to
`knowledge-commit` on its first line, the primary checkout's path on its second (a leading `~` is
the home folder), and optionally on a third the name of an environment variable that overrides
that path, for a test suite or one shell — an installer whose scripts already use one keeps it.
`ATLAS_VAULT` and `ATLAS_LAYER` override them always. The **overlay** holds the private config data
and is keyed by the `regatta/overlay` marker (one line: its checkout path; its folder name is the
name callers pass beside the role word `overlay`, overridden by `ATLAS_OVERLAY` or
`REGATTA_OVERLAY`). An installer writes the files (on the owner's Macs, the overlay's
`bootstrap.sh --config`).

Where the overlay is installed (its marker in the config dir) a missing key is None, never a
guess: a bulletin posted to a default folder while the real one sits elsewhere would be lost
without a word. Without the overlay (a stranger's install) the vault defaults to `atlas` in the XDG
data folder, a plain folder the bulletin can use; the layer and the overlay have no default.

The config dir is read here directly, not through the core: the bulletin runs at every session
start and must not cost one over a core that cannot load. `core()` is for the optional edges
(G19, G20): the core's `common`, or None.
"""
import os
import sys
from pathlib import Path

CONFIG = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
ROLES = ("layer", "vault", "overlay")
ENV = {"vault": "ATLAS_VAULT", "layer": "ATLAS_LAYER", "overlay": "ATLAS_OVERLAY"}
LIB = Path(__file__).resolve().parent


def _marker() -> Path:
    return CONFIG / "regatta" / "overlay"


def _lines(role):
    path = _marker() if role == "overlay" else CONFIG / "atlas" / role
    try:
        return [l.strip() for l in path.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    except (OSError, UnicodeDecodeError):
        return []


def key(role):
    """(name, path) from `<config>/atlas/<role>`, or from the overlay marker for `overlay`; None when
    absent, unreadable, short or relative."""
    lines = _lines(role)
    if role == "overlay":
        if not lines:
            return None
        raw = os.path.expanduser(lines[0])
        if not os.path.isabs(raw):
            return None
        p = Path(os.path.normpath(raw))
        return (p.name, p) if p.name and p.name not in (".", "..") else None
    if len(lines) < 2 or not os.path.isabs(os.path.expanduser(lines[1])):
        return None
    return lines[0], Path(lines[1]).expanduser()


def env_name(role):
    """The installer's own override variable for the role (the key's third line, or REGATTA_OVERLAY
    for `overlay`), else ATLAS_<ROLE>."""
    if role == "overlay":
        return "REGATTA_OVERLAY"
    lines = _lines(role)
    return lines[2] if len(lines) > 2 and lines[2].isidentifier() else ENV[role]


def overlay():   # the core's overlay_installed(): the overlay's marker (the `legacy` file went with B14b)
    return _marker().exists()


def repo(role):
    """The role's checkout: its environment override, else the config key, else (no overlay) the
    vault's default; None when the overlay is installed and did not write the key."""
    env = os.environ.get(ENV[role]) or os.environ.get(env_name(role))
    if env:
        return Path(env).expanduser()
    k = key(role)
    if k:
        return k[1]
    if role == "vault":
        return default_vault()
    return None


def default_vault():
    """The vault a host without the overlay gets (the XDG `atlas` folder), made on first use; None
    where the overlay is installed, which must name its vault."""
    if overlay():
        return None
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share").expanduser() / "atlas"


def missing(role):
    """The one line said when repo(role) is None."""
    if role == "overlay":
        return ("atlas: no overlay configured — %s holds no path (your overlay's bootstrap.sh --config, "
                "or %s for this shell)" % (_marker(), env_name(role)))
    return ("atlas: no %s configured — %s holds no name and path (your overlay's bootstrap.sh --config, "
            "or %s for this shell)" % (role, CONFIG / "atlas" / role, env_name(role)))


def core():
    """The regatta core's `common` module, or None. Never raises and never exits: every caller
    here is an optional edge, and a hook must not lose its session over one."""
    try:
        if "common" in sys.modules:
            return sys.modules["common"]
        if str(LIB) not in sys.path:
            sys.path.insert(0, str(LIB))
        import find_core
        for c in find_core.candidates():
            if (c / "common.py").is_file():
                sys.path.insert(0, str(c))
                import common
                return common
    except BaseException:
        return None
    return None


def tool(name):
    """A peer's path through the core's one lookup (`common.tool`), or None: the core or the peer
    missing reads the same to a caller, which names its own fallback."""
    c = core()
    try:
        return c.tool(name) if c else None
    except Exception:
        return None
