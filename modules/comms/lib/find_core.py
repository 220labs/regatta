"""Where the regatta core's hooks/ folder is, for a module's hooks and tools, before `import common`.

Canonical template: `modules/regatta/templates/find_core.py`, copied byte-for-byte into each
module's `lib/find_core.py` or `lib/core_path.py` and held identical by the core's parity case
(`modules/regatta/tests/check.sh`; code-quality S6).

In order: the checkout this file sits in (modules/regatta beside this module; through a source
shim `__file__` is the module file's own path, so this holds there too), else $REGATTA_HOME
(a checkout or an installed core directory), else
the config dir's `home` file, else the core's installPath as Claude Code recorded it in
installed_plugins.json — read back, never predicted (the design's C2). Never a fallback copy of
the core. Stdlib, Python 3.9.

Two callers, two answers to "none found" (C4). `add()` is for hooks: it puts the folder on
sys.path when there is one and otherwise does nothing, so the hook's own `import common` raises
and the hook decides — a deny hook then fails closed, the rest exit quietly (a hook never exits 2
here: on UserPromptSubmit that erases the prompt, on Stop it blocks the stop). `require()` adds to
sys.path or exits 2; `hooks()` returns the path or exits 2; `find_hooks()` returns the path or None.

Wharf and wharf-runs keep the filename `core_path.py`: one process may load both modules' scripts,
and a second `find_core` would read the first one from sys.modules.
"""
import json
import os
import sys
from pathlib import Path
from typing import List, Optional


def candidates() -> List[Path]:
    # A source bundle has no checkout path: only the receiving host's install locations apply.
    out = [Path(__file__).resolve().parents[2] / "regatta" / "hooks"] if "__file__" in globals() else []
    env_home = os.environ.get("REGATTA_HOME")
    if env_home:
        out += [Path(env_home).expanduser() / "modules" / "regatta" / "hooks",
                Path(env_home).expanduser() / "hooks"]
    cfg = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
    try:
        home = (cfg / "home").read_text(encoding="utf-8").split("\n")[0].strip()
    except (OSError, UnicodeDecodeError):
        home = ""
    if home:
        out.append(Path(home).expanduser() / "modules" / "regatta" / "hooks")
    reg = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "plugins" / "installed_plugins.json"
    try:
        data = json.loads(reg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    plugins = data.get("plugins") if isinstance(data, dict) else None
    rows = plugins.get("regatta@regatta") if isinstance(plugins, dict) else None
    if isinstance(rows, list):
        out += [Path(r["installPath"]) / "hooks" for r in rows
                if isinstance(r, dict) and isinstance(r.get("installPath"), str) and r["installPath"]]
    return out


def find_hooks() -> Optional[str]:
    """The core's hooks/ folder as a string, or None."""
    for c in candidates():
        if (c / "common.py").is_file():
            return str(c)
    return None


def _missing() -> None:
    print(f"{Path(sys.argv[0]).name}: the regatta core is missing — install the `regatta` plugin, or name a "
          "clone in the regatta config dir's `home` file (its install.sh writes it)", file=sys.stderr)
    sys.exit(2)


def hooks() -> str:
    """The core's hooks/ folder as a string, or one line on stderr and exit 2."""
    h = find_hooks()
    if h:
        return h
    _missing()
    return ""


def add() -> Optional[str]:
    """The core's hooks/ folder on sys.path, after the caller's own folder; None when not found."""
    h = find_hooks()
    if h and h not in sys.path:
        sys.path.insert(1 if sys.path else 0, h)  # cq: path-load the core bootstrap locator itself
    return h


def require() -> str:
    """Put the core's hooks/ folder on sys.path and return it, or exit 2."""
    h = add()
    if h:
        return h
    _missing()
    return ""


if __name__ == "__main__" and sys.argv[1:2] == ["--suite-lib"]:
    _h = hooks()
    _lib = Path(_h).parent / "tests" / "lib" / "suite.sh"
    if not _lib.is_file():
        print(f"{Path(sys.argv[0]).name}: regatta suite library missing at {_lib}", file=sys.stderr)
        sys.exit(2)
    print(_lib)
