"""The core's load_source, the one loader of a peer's file (docs/code-quality-2026-11-09.md S4).

Python 3.15 removed `Loader.load_module()`; `common.load_source(name, path)` does what
`SourceFileLoader(name, path)`'s load_module() did. A file that runs without the core (a hook loaded alone, a
tool a peer runs as a bare copy, a skill script) keeps a copy named `_load_source`, and its body must stay the
core's, or the copies drift one fix at a time.

    python3 load_source.py copies <repo root>   each problem as <file>:<line>: <what>, nothing when all hold
    python3 load_source.py probe <core hooks>   `ok`, or the facts that differ

`copies`: every `_load_source` under modules/ has load_source's signature and body (its docstring aside), and no
code file (Python, shell, a YAML payload) outside a tests/ folder calls the removed loader (a comment line aside, as
wharf's quality counts it).
`probe`: the facts callers lean on — a tool under bin/ (no suffix) and its attributes, the sys.modules entry,
a second load re-run into the same object, another path under the same name re-bound to it, a failed first
load leaving no entry — equal to load_module's where this Python still has it, and to the design's probe
(its srcload-3.15.md) everywhere.
"""
import ast
import importlib.machinery
import os
import sys
import tempfile
import warnings

REMOVED = ".load_" "module("   # spelled in pieces: this file is code outside the suites too
SKIP_DIRS = {"tests", "__pycache__", "node_modules", ".git"}
# the facts srcload_probe.py printed on 3.9.6, 3.14.10 and 3.15.0rc2 (docs/code-quality-2026-11-09/probes)
EXPECTED = (("p_tool_*", True, True, "p_tool_*", True, "SourceFileLoader", True, 1), (True, 2),
            (True, True, True, True, True, 3), False)


def body(lines, fn):
    """FN's statements after its docstring, as written."""
    first = fn.body[1] if len(fn.body) > 1 and isinstance(fn.body[0], ast.Expr) \
        and isinstance(getattr(fn.body[0], "value", None), ast.Constant) else fn.body[0]
    return "\n".join(lines[first.lineno - 1:fn.end_lineno])


def code_kind(path, text):
    """'py', 'sh' or None, by suffix, then by the #! line."""
    if path.endswith(".py"):
        return "py"
    if path.endswith((".sh", ".bash", ".zsh", ".yaml", ".yml")):   # shell, and a payload that carries shell
        return "sh"
    if "." in os.path.basename(path):
        return None
    head = text.split("\n", 1)[0]
    return "py" if head.startswith("#!") and "python" in head else "sh" if head.startswith("#!") and "sh" in head else None


def copies(root):
    core_path = os.path.join(root, "modules", "regatta", "hooks", "common.py")
    core_text = open(core_path, encoding="utf-8").read()
    core = next((n for n in ast.parse(core_text).body if isinstance(n, ast.FunctionDef) and n.name == "load_source"),
                None)
    if core is None:
        return ["modules/regatta/hooks/common.py: no load_source"]
    want = (ast.dump(core.args), body(core_text.split("\n"), core))
    out = []
    for d, dirs, files in os.walk(os.path.join(root, "modules")):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root)
            try:
                text = open(p, encoding="utf-8").read()
            except (OSError, UnicodeDecodeError):
                continue
            kind = code_kind(p, text)
            if kind is None:
                continue
            for i, ln in enumerate(text.split("\n"), 1):
                if REMOVED in ln and not ln.lstrip().startswith("#"):
                    out.append("%s:%d: calls load_module (Python 3.15 removed it): the core's load_source" % (rel, i))
            if kind != "py" or "def _load_source(" not in text:
                continue
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            lines = text.split("\n")
            for n in ast.walk(tree):
                if isinstance(n, ast.FunctionDef) and n.name == "_load_source" and (ast.dump(n.args), body(lines, n)) != want:
                    out.append("%s:%d: _load_source's signature or body is not common.load_source's" % (rel, n.lineno))
    return out


def facts(load, tool, tool2, bad, tag):
    for n in ("p_tool_" + tag, "p_bad_" + tag):
        sys.modules.pop(n, None)
    m = load("p_tool_" + tag, tool)
    first = (m.__name__.replace(tag, "*"), m.__file__ == tool, m.HERE == tool, m.__spec__.name.replace(tag, "*"),
             m.__spec__.origin == tool, type(m.__loader__).__name__, sys.modules.get("p_tool_" + tag) is m, m.COUNT)
    m2 = load("p_tool_" + tag, tool)
    again = (m2 is m, m.COUNT)
    m3 = load("p_tool_" + tag, tool2)   # another path under the same name
    edge = (m3 is m, m3.__file__ == tool2, m3.__spec__.origin == tool2, m3.HERE == tool2, getattr(m3, "SECOND", None),
            m3.COUNT)
    try:
        load("p_bad_" + tag, bad)
        failed = "no raise"
    except RuntimeError:
        failed = ("p_bad_" + tag) in sys.modules
    return first, again, edge, failed


def old(name, path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return getattr(importlib.machinery.SourceFileLoader(name, path), "load_" "module")()


def probe(hooks):
    sys.path.insert(0, hooks)
    import common
    sys.dont_write_bytecode = True   # the fixtures leave no __pycache__ behind
    with tempfile.TemporaryDirectory(prefix="load-source-") as d:
        return judged(common, os.path.join(d, "tool"), os.path.join(d, "tool2"), os.path.join(d, "bad.py"))


def judged(common, tool, tool2, bad):
    with open(tool, "w") as fh:
        fh.write("#!/usr/bin/env python3\nCOUNT = globals().get('COUNT', 0) + 1\nHERE = __file__\n")
    with open(tool2, "w") as fh:
        fh.write("#!/usr/bin/env python3\nCOUNT = globals().get('COUNT', 0) + 1\nHERE = __file__\nSECOND = True\n")
    with open(bad, "w") as fh:
        fh.write("X = 1\nraise RuntimeError('boom')\n")
    new = facts(common.load_source, tool, tool2, bad, "new")
    out = []
    if new != EXPECTED:
        out.append("load_source: %r, not the design's %r" % (new, EXPECTED))
    if hasattr(importlib.machinery.SourceFileLoader, "load_" "module"):
        was = facts(old, tool, tool2, bad, "old")
        if was != new:
            out.append("load_module: %r, load_source: %r" % (was, new))
    return out


def main(argv):
    if len(argv) != 2 or argv[0] not in ("copies", "probe"):
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    out = copies(argv[1]) if argv[0] == "copies" else probe(argv[1])
    print("\n".join(out) if out else ("" if argv[0] == "copies" else "ok"))
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
