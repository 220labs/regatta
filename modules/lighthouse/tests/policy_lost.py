"""Run a tool whose guard list stops reading after its start (names-open S10: a policy lost mid-run names nothing).

    python3 policy_lost.py <core hooks dir> <the guard list's path> <tool> [args…]

A guard list that never read fails the core's import, so every tool stops at once. The case worth proving is later:
the core loads, the list is lost, and the tool must hold back each name it would have said. The path is made a folder
here and stays one: the caller removes it. No bytecode is left beside the tool."""
import os
import runpy
import sys

hooks, guard, tool = sys.argv[1:4]
sys.dont_write_bytecode = True
sys.path.insert(0, hooks)
import common  # noqa: E402,F401  loaded while the list reads, as the tool then finds it

if os.path.isfile(guard):
    os.unlink(guard)
os.makedirs(guard, exist_ok=True)
sys.argv = sys.argv[3:]
runpy.run_path(tool, run_name="__main__")
