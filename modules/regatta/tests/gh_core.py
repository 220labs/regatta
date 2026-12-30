"""Every module tool that starts gh imports the core, or is named here (docs/vendor-github-parity-redo-2026-12-21.md
S9, R4).

The core, at import, drops the gh gate's folder from PATH and the no-token GH_TOKEN, so a module tool's own gh runs as
the host's login, unjudged, as before the gate. A tool that starts gh without importing the core would meet the gate
once a launcher puts it first on PATH (S4). This walks the modules' code (tests and the vscode extension aside), finds
each file that starts gh (an argv beginning "gh", a which("gh"), an `or "gh"` default; in a shell file a gh line, which
can never import the core), and fails one whose text never imports the core and
that NO_CORE does not name with its reason, and a NO_CORE row whose file is here but starts no gh or imports the core
now (a row whose file is absent stands: the public twin holds only its allowlisted files). A tool that imports the core
lazily counts as importing it; its gh must run after that import. Prints `ok`, else each failure.

    python3 -I gh_core.py <repo root>
"""
import os
import re
import sys

# path: why it starts gh without the core in its own text
NO_CORE = {
    "modules/gmail-rig/lib/gmailwatch.py": "loaded by bin/gmail-rig and gmaillib; its gh runs only with the core "
                                           "gmaillib.load_comms() imported (its `common` argument)",
    "modules/outlook-rig/lib/outlookwatch.py": "loaded by bin/outlook-rig; its gh runs only with the core "
                                               "load_comms() imported (its `c.common` argument)",
    "modules/helm/bin/backlog_sources.py": "loaded by keel and helm's backlog tools, which import the core (keel's "
                                           "core(), helmlib's _common())",
    "modules/helm/bin/backlog_bugs.py": "runs gh through backlog.py, which imports helmlib, whose _common() loads the core",
    "modules/helm/bin/backlog_start.py": "imports helmlib, whose _common() loads the core (lazily: S4's carry)",
    "modules/helm/bin/day_ships.py": "imports helmlib, whose _common() it calls right before its one gh run",
    "modules/helm/bin/gh_prs.py": "loaded by helmlib and day_brief, which import the core (helmlib's _common()) before it",
    "modules/helm/bin/issues.py": "imports helmlib, whose _common() loads the core (lazily: S4's carry)",
    "modules/helm/bin/scope_reports.py": "imports helmlib, whose _common() loads the core (lazily: S4's carry)",
    "modules/lighthouse/bin/hookwatch": "no core by design (its header: it must run when the core broke); launchd "
                                        "runs it, and a session's `hookwatch scan` meets the gate (S4's carry)",
    "modules/lighthouse/bin/mac-setup": "never in a session: a fresh account's setup, run by hand in a terminal",
    "modules/lighthouse/lib/ops_prs.py": "loaded by bin/ops, which imports the core; its gh runs in functions called "
                                         "after that",
    "modules/wharf-runs/bin/builder-user": "never in a session: run as root (sudo), by hand or over builder-host's ssh",
    "modules/shakedown/bin/shakedown_build.py": "loaded by bin/shakedown, which imports the core before it",
    "modules/shakedown/bin/shakedown_node.py": "loaded by bin/shakedown, which imports the core before it",
    "modules/shakedown/targets/live.py": "loaded by bin/shakedown's runner, after the core",
    "modules/wharf-runs/lib/ghpoll.py": "loaded by bin/check_ci.py, which imports the core",
    "modules/wharf/bin/reviewed": "imports its own lib/reviewed.py first, which imports the core",
    "modules/wharf/bin/runner-daemon": "never in a session: run by hand as root on a runner Mac; its one gh call is "
                                       "`--version`, as the runner's login (without root it starts none)",
    "modules/wharf/lib/garm_floor.py": "never in a session: a CI runner host's systemd service "
                                       "(templates/runner/garm-floor.service)",
}
CORE_FILE = "modules/regatta/hooks/common.py"
SKIP_DIRS = {"tests", "node_modules", "vscode", "__pycache__", ".git"}
SKIP_EXT = (".md", ".json", ".txt", ".tsv", ".ts", ".js", ".html", ".css", ".svg", ".plist", ".yml", ".yaml", ".toml")
# an argv list whose first word is "gh", a call or tuple whose first argument is "gh" with more after it, which("gh"),
# a default `… or "gh"` (an override's fallback: `os.environ.get("X_GH") or "gh"`); never `f("gh")` alone, a word
# compared or counted (bench's hit("gh"))
STARTS_GH = re.compile(r"""(?:\[\s*["']gh["']\s*[,\]]|\(\s*["']gh["']\s*,|which\(\s*["']gh["']\s*\)|\bor\s+["']gh["'])""")
# a shell line running gh: `command -v gh`, `"$gh"` started, or a gh verb at a command's start
SH_GH = re.compile(r"""(?:command\s+-v\s+gh\b|^\s*"?\$\{?gh\}?"?\s|(?:^|[;&|(`]|\$\(|\bthen\b|\bdo\b|&&|\|\|)\s*gh\s+[a-z])""")
IMPORTS_CORE = re.compile(r"""^\s*(?:import common\b|from common import\b)""", re.M)


def code_text(path):
    """("py" or "sh", the file's text) for Python (a .py, or a script whose first line names python) and shell (a .sh,
    or a script whose first line names sh or bash), else None."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return None
    first = text.split("\n", 1)[0]
    if path.endswith(".py") or "python" in first:
        return "py", text
    if path.endswith(".sh") or (first.startswith("#!") and re.search(r"\b(?:ba)?sh\b", first)):
        return "sh", text
    return None


def starts_gh(kind, text):
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    if kind == "py":
        return bool(STARTS_GH.search("\n".join(lines)))
    return any(SH_GH.search(line) for line in lines if not line.lstrip().startswith(("echo", "printf")))


def scan(root):
    """{relative path: imports the core} for every module file that starts gh."""
    out = {}
    for top, dirs, files in os.walk(os.path.join(root, "modules")):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if name.endswith(SKIP_EXT) or name.startswith("test_"):
                continue
            path = os.path.join(top, name)
            rel = os.path.relpath(path, root)
            got = code_text(path)
            if rel != CORE_FILE and got is not None and starts_gh(*got):
                out[rel] = got[0] == "py" and bool(IMPORTS_CORE.search(got[1]))
    return out


def main(root):
    found = scan(root)
    bad = ["%s starts gh and never imports the core: import it before its gh runs, or name it in NO_CORE "
           "with why (tests/gh_core.py)" % p for p, core in sorted(found.items()) if not core and p not in NO_CORE]
    bad += ["NO_CORE names %s, which imports the core now: drop the row" % p for p in sorted(NO_CORE) if found.get(p)]
    # a row whose file is absent stands (the public twin holds only its allowlisted files); one present that starts no
    # gh is stale
    bad += ["NO_CORE names %s, which starts no gh here: drop the row" % p for p in sorted(NO_CORE)
            if p not in found and os.path.exists(os.path.join(root, p))]
    if not any(found.values()):
        bad.append("no module file imports the core and starts gh: the scan reads nothing")
    print("\n".join(bad) or "ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
