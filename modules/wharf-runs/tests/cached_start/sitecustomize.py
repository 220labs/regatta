"""Start the checkout's own Python tools from Python's bytecode cache, for the suites alone (wharf-runs-test-time, 2026-12-28).

Python compiles the script it is given at every start and caches only what is imported, so each `dispatch-queue …` a case
runs spent about 0.7 s compiling the same 2.3 MB. With this folder on PYTHONPATH and WHARF_RUNS_CACHED_MODULES naming the
modules/ under test (cached_start.sh), a script directly in a module's bin/ or libexec/ there runs as `__main__` through
Python's own road for a script path an importer claims (the one a zip or a folder with a __main__.py takes), its code read by
SourceFileLoader: the cache every import uses, stale once the source's time or size moves. Any other script, a case's
copy of a tool among them, a `-I`, `-P` or `-S` start and an `env -i` one start as they always did. That road sets the script's
`__spec__` and `__package__`, both None in a plain start, and from Python 3.14 argparse names the program by the first: they are
put back to None as the script's first line is about to run.
"""
import os
import sys

LEFT = ("lighthouse", "bin", "drive-limits")   # prime.py's LEFT, and why: no cache of it may stand in the checkout


def _claim(path):
    try:
        return _claimed(path)
    except OSError as e:   # no working directory any more: a path hook may say only that the path is not its own
        raise ImportError(path) from e


def _claimed(path):
    root = os.environ.get("WHARF_RUNS_CACHED_MODULES")
    if not root or getattr(sys.flags, "safe_path", False) or os.path.abspath(path) != os.path.abspath((getattr(sys, "argv", None) or [""])[0]):
        raise ImportError(path)
    folder, name = os.path.split(os.path.realpath(path))
    parts = os.path.relpath(folder, os.path.realpath(root)).split(os.sep)
    if not name or len(parts) != 2 or parts[0] == os.pardir or parts[1] not in ("bin", "libexec") or (*parts, name) == LEFT or not os.path.isfile(path):
        raise ImportError(path)
    from importlib.machinery import ModuleSpec, SourceFileLoader

    class Script(SourceFileLoader):
        def get_code(self, fullname):
            code = super().get_code(fullname)
            sys.path[0] = folder   # a script's own folder, as a plain start puts it
            sys.path_hooks.remove(_claim)
            sys.path_importer_cache.pop(path, None)

            def first(frame, _event, _arg):
                if frame.f_code is code:
                    sys.setprofile(None)
                    frame.f_globals.update(__spec__=None, __package__=None)

            sys.setprofile(first)
            return code

    class Finder:
        @staticmethod
        def find_spec(fullname, target=None):
            if fullname != "__main__":
                return None
            spec = ModuleSpec(fullname, Script(fullname, path), origin=path)
            spec.has_location = True
            return spec

    return Finder


sys.path_hooks.insert(0, _claim)
