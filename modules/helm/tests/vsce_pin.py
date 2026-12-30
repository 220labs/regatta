"""marketplace.yml's publish job names vsce by hand (`npx --yes @vscode/vsce@X`: no checkout beside the OIDC token)
while the build job packages with the extension lock's: a lock moved alone would publish on another vsce, and 4.0.0's
OIDC exchange is one the Marketplace refuses (the workflow's header). Held here, a serial part of its own reading the
checkout from this file's path, never inside `vscode()`: that part builds a copy holding no .github/, and helm's
Workflow case runs check.sh in a tree with neither file (round-1 review). A missing file fails, never skips."""
import json
from pathlib import Path
import re
import sys

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
LOCK = MODULE / "vscode" / "package-lock.json"
WORKFLOW = ROOT / ".github" / "workflows" / "marketplace.yml"


def main():
    try:
        locked = json.loads(LOCK.read_text())["packages"]["node_modules/@vscode/vsce"]["version"]
        pins = re.findall(r"@vscode/vsce@(\d+\.\d+\.\d+)", WORKFLOW.read_text())
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"FAIL: cannot read the vsce pin or lock ({type(e).__name__}: {e})")
        return 1
    if not pins:
        print("FAIL: marketplace.yml names no pinned @vscode/vsce")
        return 1
    bad = [p for p in pins if p != locked]
    if bad:
        print(f"FAIL: marketplace.yml pins @vscode/vsce@{bad[0]}, the extension's lock {locked}")
        return 1
    print(f"ok: marketplace.yml publishes with the lock's @vscode/vsce {locked}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
