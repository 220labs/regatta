#!/usr/bin/env python3
"""SessionStart hook: every registered repo's auto-memory, in every login dir here, behind its link.

Claude Code writes a project's auto-memory to `<login dir>/projects/<slug>/memory`. Atlas keeps it
in a home — the vault's `memory/<repo>/` (by path where two repos share the name), or a confidential scope's knowledge repo — reached by a
link there (`bin/knowledge-home`'s rule). A login dir nobody linked writes a plain folder the vault,
the other Macs and the weekly dream never see: on one Mac six projects' memory sat so until the
embark of 2026-11-09 (D3, answered "apply, on all hosts"). So each session start runs
`knowledge-home adopt --all --quiet`: a fresh login dir gets the links, a plain folder is merged
into its home (nothing there overwritten) and linked back.

Quiet by design: it prints only what it changed or refused, at most a few lines, and nothing on a
host where all is linked. A repo whose home is elsewhere (its scope's knowledge repo not cloned
here, no vault configured) is passed by. Never blocks a session: any failure is one line, exit 0.
Runs user-wide on SessionStart once the overlay's bootstrap.sh --hooks wires it. Stdlib and the core's
`common` (for its log dir) only: what a start cuts from its line is kept whole in `memory-links.log` there.
"""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

KH = Path(__file__).resolve().parent.parent / "bin" / "knowledge-home"
LIB = Path(__file__).resolve().parent.parent / "lib"
TIMEOUT = 20   # seconds: a few stats per repo and login dir; a run past it is left to the next start
SHOW = 4
LOG_MAX = 200_000   # characters of earlier runs the log keeps


def keep(lines):
    """Add this run's whole output to the log in the core's log dir, cut to its newest part past LOG_MAX: a later
    start that only repeats a refusal keeps what an earlier one moved. → the file, or None where it cannot be written."""
    try:
        sys.path.insert(0, str(LIB))  # cq: path-load atlas's own lib, as knowledge-home
        import find_core
        sys.path.insert(0, find_core.hooks())  # cq: path-load the core's common, found as every atlas tool
        import common
        f = Path(common.LOG_DIR) / "memory-links.log"
        f.parent.mkdir(parents=True, exist_ok=True)
        old = f.read_text(encoding="utf-8", errors="replace")[-LOG_MAX:] if f.exists() else ""
        f.write_text(old + time.strftime("== %Y-%m-%dT%H:%M:%S%z\n") + "".join(l + "\n" for l in lines), encoding="utf-8")
        return f
    except Exception:  # noqa: BLE001  # cq: broad-except no log kept, the hint says check
        return None


def main() -> int:
    try:
        sys.stdin.read()   # the event payload; nothing in it changes what we do
    except (OSError, ValueError):   # a closed or undecodable stdin: nothing in it is read
        pass
    # Popen, never run(timeout=): on expiry run() waits for the killed child, which one stuck in the kernel on a
    # hung mount never lets end (traps-portable). Killed by its group and left, the start goes on.
    r = subprocess.Popen([sys.executable, str(KH), "adopt", "--all", "--quiet"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        stdout, stderr = r.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(r.pid, signal.SIGKILL)
        except OSError:   # it ended meanwhile
            pass
        print(f"🧠 memory links: knowledge-home adopt --all ran past {TIMEOUT} s — left for the next session start")
        return 0
    lines = [l.strip() for l in (stdout + stderr).splitlines() if l.strip()]
    if not lines:
        return 0
    err = [l.strip() for l in stderr.splitlines() if l.strip()]
    if r.returncode and any(l.startswith("Traceback") for l in err):   # a crash: its last line is the cause, what it did before is logged
        log = keep(lines) if stdout.strip() else None
        print(f"🧠 memory links (atlas): knowledge-home failed: {err[-1]}" + (f" (what it did first: {log})" if log else ""))
        return 0
    more = ""
    if len(lines) > SHOW:   # what this run did is said once: kept whole in a log, as a dry run would show only what is left
        log = keep(lines)
        more = f" (+{len(lines) - SHOW} more: {log})" if log else f" (+{len(lines) - SHOW} more; `{KH} check` shows what is left)"
    print("🧠 memory links (atlas): " + " · ".join(lines[:SHOW]) + more)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001  # cq: broad-except a hook never blocks a start
        print(f"memory_links: {e}", file=sys.stderr)
        sys.exit(0)
