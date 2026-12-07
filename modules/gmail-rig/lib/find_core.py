"""Where the regatta core's hooks/ folder is, for gmail-rig before importing `common`."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def candidates() -> list[Path]:
    """Candidate directories holding `common.py` (sibling checkout first, then REGATTA_HOME, config, plugins)."""
    out: list[Path] = [Path(__file__).resolve().parents[2] / "regatta" / "hooks"]
    env_home = os.environ.get("REGATTA_HOME")
    if env_home:
        out.append(Path(env_home).expanduser() / "modules" / "regatta" / "hooks")
        out.append(Path(env_home).expanduser() / "hooks")
    cfg = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
    try:
        home = (cfg / "home").read_text(encoding="utf-8").split("\n", maxsplit=1)[0].strip()
    except (OSError, UnicodeDecodeError):
        home = ""
    if home:
        out.append(Path(home).expanduser() / "modules" / "regatta" / "hooks")
    reg = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "plugins" / "installed_plugins.json"
    try:
        rows = json.loads(reg.read_text(encoding="utf-8")).get("plugins", {}).get("regatta@regatta") or []
        out += [Path(r["installPath"]) / "hooks" for r in rows if isinstance(r, dict) and r.get("installPath")]
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return out


def hooks() -> str:
    """Return the first core hooks directory containing `common.py`, or exit 2."""
    for c in candidates():
        if (c / "common.py").is_file():
            return str(c)
    print(f"{Path(sys.argv[0]).name}: the regatta core is missing — install `regatta` or set REGATTA_HOME",
          file=sys.stderr)
    sys.exit(2)
