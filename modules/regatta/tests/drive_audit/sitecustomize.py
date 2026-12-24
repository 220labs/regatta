"""The core check's G4 harness (docs/orca-launcher-2026-10-24.md, S4): on PYTHONPATH, every python a
case starts loads it, and it logs each open() of a file under DRIVE_AUDIT_ROOT — the fixture's stand-in
for a shared drive — with the first frame outside the standard library, so a failure names the line.

Python's own audit event (`open`, 3.8+) is the ground truth: Path.read_text, open() and os.open all
raise it, in the hook and in every python the hook starts (they inherit PYTHONPATH). A stat that
follows a link is no open and is not seen. For isolated `python -I -c` workers the harness explicitly
loads this hook in the child, preserving -I, and attributes its opens to the launching call site.
Inert without both variables.
"""
import os
import subprocess
import sys

ROOT, LOG = os.environ.get("DRIVE_AUDIT_ROOT"), os.environ.get("DRIVE_AUDIT_LOG")

if ROOT and LOG:
    _root = os.path.realpath(ROOT)
    _stdlib = os.path.dirname(os.__file__)

    def _audit(event, args):
        if event != "open" or not args or isinstance(args[0], int):
            return
        try:
            real = os.path.realpath(os.fsdecode(args[0]))
        except (TypeError, ValueError):
            return
        if real != _root and not real.startswith(_root + os.sep):
            return   # the log's own open lands here too: it is outside the root
        f = sys._getframe(1)
        while f is not None and (f.f_code.co_filename.startswith(_stdlib) or f.f_code.co_filename == __file__):
            f = f.f_back
        where = f"{f.f_code.co_filename}:{f.f_lineno}" if f is not None else "?"
        if f is not None and f.f_code.co_filename == "<string>":
            where = os.environ.get("DRIVE_AUDIT_CALLER", where)
        with open(LOG, "a", encoding="utf-8") as out:
            out.write(f"{real} at {where}\n")

    sys.addaudithook(_audit)

    class AuditedPopen(subprocess.Popen):
        def __init__(self, args, *a, **kw):
            if (isinstance(args, (list, tuple)) and args
                    and os.path.basename(os.fsdecode(args[0])).startswith("python")
                    and "-I" in args and "-c" in args):
                args = list(args)
                i = args.index("-c") + 1
                if i < len(args):
                    frame = sys._getframe(1)
                    while frame is not None and (frame.f_code.co_filename.startswith(_stdlib)
                                                 or frame.f_code.co_filename == __file__):
                        frame = frame.f_back
                    env = dict(os.environ if kw.get("env") is None else kw["env"])
                    env["DRIVE_AUDIT_CALLER"] = (f"{frame.f_code.co_filename}:{frame.f_lineno}"
                                                 if frame is not None else "?")
                    kw["env"] = env
                    args[i] = f"import runpy; runpy.run_path({__file__!r});\n" + args[i]
            super().__init__(args, *a, **kw)

    subprocess.Popen = AuditedPopen
