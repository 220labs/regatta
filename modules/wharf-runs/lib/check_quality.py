"""Run the contract's quality gate before asking or waiting for CI. Only a finding ends the check."""
from __future__ import annotations

import contextlib
import shlex
import subprocess
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from check_ci import CI

SCRIPT = "modules/wharf/bin/quality"
BOUND = 120
FINDING = b"quality: FAIL "   # the gate's own closing line; a crash exits 1 without it


class Failed(Exception):
    """Quality reported a finding on the committed head."""


def find(ci: CI, commands: list[str]) -> tuple[str, list[str]] | None:
    for command in commands:
        # No shell runs it here, so a command with shell syntax (`|| true`, a redirect) is left to CI.
        if SCRIPT not in command or any(c in command for c in "|&;<>$`"):
            continue
        # Ignore words that cannot be read as a plain command, or just mention the path.
        with contextlib.suppress(ValueError):
            script = ci.script_of(command)
            argv = shlex.split(command)
            if script in (SCRIPT, "./" + SCRIPT) and (argv[0] == script or argv[:2] == ["python3", script]):
                return command, argv
    return None


def run(ci: CI, commands: list[str]) -> None:
    match = find(ci, commands)
    if not match:
        return
    command, argv = match
    head = ci.git("rev-parse", "HEAD")
    if ci.quality_checked == (head, command):
        return
    ci.quality_checked = (head, command)  # the post-fetch refresh often reads the same tip and line
    start = time.monotonic()
    log = ci.out / "quality.log"
    try:
        if not (ci.wt / SCRIPT).is_file():
            raise FileNotFoundError(SCRIPT)
        with log.open("wb") as output:
            proc = ci.active_proc = subprocess.Popen(
                argv, cwd=ci.wt, stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                start_new_session=True, env=getattr(ci.common, "gated_env", lambda: None)())
            try:
                code = proc.wait(timeout=BOUND)
            except subprocess.TimeoutExpired:
                ci.stop_local(proc)
                print("check: quality timed out after %gs, continuing to CI" % BOUND, flush=True)
                return
            finally:
                ci.active_proc = None
        found = code == 1 and any(row.startswith(FINDING) for row in log.read_bytes().splitlines())
    except OSError as e:
        print("check: quality could not start (%s), continuing to CI" % type(e).__name__, flush=True)
        return
    if not found:  # a pass, a crash (1 as well), or 2 for usage or an unreadable base
        if code:
            print("check: quality gave no verdict (exit %d), continuing to CI" % code, flush=True)
        return
    # The vendor fix turn finds a local command's logs by its place in the summary, and this is the summary's
    # first row: an input stopped when the PR turned DIRTY may have left a log under that number.
    for stale in ci.out.glob("local-01-*.log"):
        stale.unlink()
    name = "local-01-quality.log"
    log.replace(ci.out / name)
    with (ci.out / ".check-commands.tsv").open("a") as rows:
        rows.write("1\t%s\t%s\n" % (name, command))
    ci.say(time.strftime("%H:%M") + " rc=1 %ds %s" % (time.monotonic() - start, command))
    raise Failed("quality failed")
