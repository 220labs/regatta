"""One sandbox: fail any seatbelt profile, proxy or vendor CLI start composed outside vendorbox.py and fence.py.

S9 of docs/one-sandbox-2026-11-21.md (R10, G1, G5):
  python3 vendorbox_lint.py <repo root>    # each finding as `<file>:<line>: <what>`, empty and exit 0 when clean

What this checks across modules/ outside tests/:
  - Seatbelt profiles: no SBPL profile strings, fence.write_profile/probe/wrap/wrap_as/share_box/stage_install
    calls, fence.profile() outside renderrelay.py, or sandbox-exec commands outside renderrelay.py's Chrome wrapper.
  - Proxies: no fence.Proxy() / Proxy() definitions or calls, and no HTTP CONNECT proxy handlers.
  - Vendor CLI starts: no vendor turn or box scratch composition outside vendorbox.py and fence.py; callers use
    vendorbox.Box / listing() while adapters keep each CLI's argv builder and stream parsing.

An argv is read where it is written out at the call, through `args=`, or through a name the same function (or the
module) assigns a list, tuple or `+` concatenation to; `subprocess` and `os` are read under any import alias, and so
is a module's own wrapper (a module-level function passing its first parameter to one of them, as sparks' `run`). A
code file the lint cannot decode or parse is a finding, never skipped. Exempted by name, each a live probe of a
vendor's own sandbox or no vendor arm at all: node-up's `codex_probe` (its temp scratch), builder-host's `probe_ask`
and `probe_sandbox` (agy's own sandbox probe), sparks' `route` (the owner's Read/Glob/Grep router on the
owner's own projects under `dontAsk`) and sextant-run's `run` (the weekly `/sextant` session on the owner's login). Not read: code inside a string run as `python3 -c` (builder-host's `SANDBOX`
and node-up's `codex_probe` body each start `codex sandbox` that way, probing Codex's own wall), an argv built by
`.append`, a string command (`os.system`, `shell=True`) and a binary named by its path. A static scan misses a start
spelt to evade it; it holds the repo's own ways of writing one.
"""
import ast
import os
import re
import sys
import warnings

SKIP_DIRS = {"tests", "__pycache__", "node_modules", ".git"}
ALLOWED_COMPOSE = {"modules/regatta/hooks/fence.py", "modules/regatta/hooks/vendorbox.py"}
RENDER_RELAY = "modules/wharf-runs/bin/renderrelay.py"
COUNCIL_PATH = "modules/wharf/bin/council"
BOX_CALLERS = {
    "modules/wharf-runs/bin/vendorlib.py": ("Box", "run"),
    "modules/wharf-runs/bin/agybuild.py": ("Box", "run"),
    "modules/wharf-runs/bin/harness_adapters/agy.py": ("Box", "run"),
    "modules/wharf-runs/bin/harness_adapters/orca.py": ("Box", "command"),
    "modules/wharf-runs/bin/harness_adapters/codex.py": ("Box", "run", "seatbelt", "wrap"),
    "modules/wharf/bin/council": ("Box", "seatbelt", "wrap", "listing"),
}
CODEX_ADAPTER = "modules/wharf-runs/bin/harness_adapters/codex.py"
OWNER_SESSIONS = {("modules/sextant/bin/sparks", "route"), ("modules/sextant/libexec/sextant-run", "run")}
AGY_ADAPTER = "modules/wharf-runs/bin/harness_adapters/agy.py"

SBPL_MARKERS = (
    "(version 1)",
    "(deny default)",
    "(allow default)",
    "(allow file-",
    "(deny file-",
    "(allow network",
    "(deny network",
    "(allow process-",
    "(allow mach-",
    "(allow sysctl",
    "(allow ipc-",
    "(allow pseudo-tty",
)
FENCE_ONLY_CALLS = {"write_profile", "probe", "wrap", "wrap_as", "share_box", "stage_install", "Proxy"}
FENCE_RECEIVERS = {"fence", "f"}
FENCE_CALLERS = {"_fence", "core_fence"}
BOX_TEMP_PREFIXES = ("vendor-turn.", "agy-tmp.", "agy-build.", "codex-run-", "codex-worker-")
SUBPROC_ATTRS = {"Popen", "run", "call", "check_call", "check_output"}
EXEC_ATTRS = {"execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe", "system"}
EXEC_ARGV_AT = {"execv": 1, "execve": 1, "execvp": 1, "execvpe": 1}   # os.exec*'s argv list; the rest take arg 0
SANDBOX_EXEC_NAMES = ("sandbox-exec", "/usr/bin/sandbox-exec")
HTTP_SERVER_NAMES = ("BaseHTTPRequestHandler", "HTTPServer", "ThreadingHTTPServer", "socketserver",
                     "StreamRequestHandler")
ADAPTER_LEAKS = ("--input-format", "--skip-git-repo-check", "model_reasoning_effort")
FAST_PY_TOKENS = (
    SBPL_MARKERS
    + BOX_TEMP_PREFIXES
    + ("Proxy", "do_CONNECT", "SANDBOX_EXEC", "sandbox-exec", "write_profile", ".probe(", ".wrap(", ".wrap_as(",
       ".share_box(", ".stage_install(", ".profile(", "Broker(", "codex", "claude", "agy", "vb.real", "CONNECT")
)
SH_VENDOR_TURN = re.compile(
    r"(?:^|[;&|(\s])(?:codex(?:\s+-[-\w]+(?:[ =][^-\s]\S*)?)*\s+(?:exec|e|review|sandbox)\b"
    r"|agy\s+[^\n#]*--input-format"
    r"|claude\s+[^\n#]*(?:-p|--print)\b[^\n#]*(?:--tools\b(?!\s+(?:''|\"\")(?:\s|$))|--allowedTools|--allowed-tools))"
)
SH_SANDBOX_EXEC = re.compile(r"(?:^|[;&|(\s/])sandbox-exec(?:\s|$)")


def code_kind(path, text):
    """'py', 'sh' or None, by suffix, then by the #! line."""
    if path.endswith(".py"):
        return "py"
    if path.endswith((".sh", ".bash", ".zsh", ".yaml", ".yml")):
        return "sh"
    if "." in os.path.basename(path):
        return None
    head = text.split("\n", 1)[0]
    if head.startswith("#!") and "python" in head:
        return "py"
    return "sh" if head.startswith("#!") and "sh" in head else None


def _string_values(node):
    """All literal strings inside an AST subtree."""
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _call_names(node):
    """All simple function/attribute names called inside an AST subtree."""
    names = []
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            if isinstance(n.func, ast.Name):
                names.append(n.func.id)
            elif isinstance(n.func, ast.Attribute):
                names.append(n.func.attr)
    return names


def _is_fence_expr(node):
    """Whether NODE refers to the core's fence module."""
    if isinstance(node, ast.Name):
        return node.id in FENCE_RECEIVERS
    if isinstance(node, ast.Attribute):
        return node.attr == "fence"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id in FENCE_CALLERS
    return False


def _aliases(tree):
    """The names `subprocess` and `os` (and their functions) are bound to in TREE, under any import alias:
    ({module alias: module}, {function alias: (module, function)})."""
    mods, funcs = {"subprocess": "subprocess", "os": "os"}, {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name in ("subprocess", "os"):
                    mods[a.asname or a.name] = a.name
        elif isinstance(n, ast.ImportFrom) and n.module in ("subprocess", "os"):
            for a in n.names:
                funcs[a.asname or a.name] = (n.module, a.name)
    return mods, funcs


def _exec_kind(call, mods, funcs):
    """(module, function) when CALL is subprocess.<run/Popen/...> or os.<exec*/system>, under any alias; else None."""
    fn = call.func
    if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id in mods:
        mod, attr = mods[fn.value.id], fn.attr
    elif isinstance(fn, ast.Name) and fn.id in funcs:
        mod, attr = funcs[fn.id]
    else:
        return None
    if (mod == "subprocess" and attr in SUBPROC_ATTRS) or (mod == "os" and attr in EXEC_ATTRS):
        return mod, attr
    return None


def _wrappers(tree, mods, funcs):
    """Module-level functions that pass their first parameter as the argv of a subprocess or os start."""
    out = set()
    for fn in getattr(tree, "body", []):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or not fn.args.args:
            continue
        first = fn.args.args[0].arg
        for n in ast.walk(fn):
            if isinstance(n, ast.Call):
                kind = _exec_kind(n, mods, funcs)
                argv = _argv_node(n, kind) if kind else None
                if isinstance(argv, ast.Name) and argv.id == first:
                    out.add(fn.name)
                    break
    return out


def _argv_node(call, kind):
    """The AST node holding CALL's argv: the positional (os.execv*'s second), else `args=`."""
    at = EXEC_ARGV_AT.get(kind[1], 0) if kind[0] == "os" else 0
    if len(call.args) > at:
        return call.args[at]
    return _kw_value(call, "args")


def _assigns(scope):
    """{name: [value nodes]} for every plain assignment in SCOPE, nested functions left out."""
    out = {}
    todo = list(getattr(scope, "body", []))
    while todo:
        n = todo.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)) and n is not scope:
            continue
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    out.setdefault(t.id, []).append(n.value)
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign)) and isinstance(n.target, ast.Name) and n.value is not None:
            out.setdefault(n.target.id, []).append(n.value)
        todo.extend(ast.iter_child_nodes(n))
    return out


def _resolve(node, scopes, depth=0, seen=None):
    """NODE with each Name resolved, through SCOPES' assignments (innermost first), to the nodes it was assigned:
    a list of nodes whose literal strings and calls stand for the argv."""
    seen = set() if seen is None else seen
    out = [node]
    if depth > 4:
        return out
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and n.id not in seen:
            seen.add(n.id)
            for sc in scopes:
                if n.id in sc:
                    for v in sc[n.id]:
                        out.extend(_resolve(v, scopes, depth + 1, seen))
                    break
    return out


def _kw_value(call, name):
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


class _LintVisitor(ast.NodeVisitor):
    """Single-pass AST checker for seatbelt profiles, proxies, and vendor CLI starts."""

    def __init__(self, rel, has_vb, has_http, tree=None):
        self.mods, self.fns = _aliases(tree) if tree is not None else ({"subprocess": "subprocess", "os": "os"}, {})
        self.scopes = [_assigns(tree)] if tree is not None else [{}]
        self.wrappers = _wrappers(tree, self.mods, self.fns) if tree is not None else set()
        self.rel = rel
        self.has_vb = has_vb
        self.has_http = has_http
        self.out = []
        self.docs = set()
        self.funcs = []
        self.connect_line = 0

    def _mark_doc(self, node):
        if node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                self.docs.add(first.value)

    def visit_Module(self, node):
        self._mark_doc(node)
        self.generic_visit(node)

    def visit_ClassDef(self, node):
        if node.name == "Proxy":
            self.out.append("%s:%d: Proxy defined outside fence.py" % (self.rel, node.lineno))
        self._mark_doc(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        if node.name == "Proxy":
            self.out.append("%s:%d: Proxy defined outside fence.py" % (self.rel, node.lineno))
        elif node.name == "do_CONNECT":
            self.out.append("%s:%d: CONNECT proxy handler defined outside fence.py" % (self.rel, node.lineno))
        self._mark_doc(node)
        self.funcs.append(node.name)
        self.scopes.insert(0, _assigns(node))
        self.generic_visit(node)
        self.scopes.pop(0)
        self.funcs.pop()

    def visit_AsyncFunctionDef(self, node):
        self.visit_FunctionDef(node)

    def visit_Constant(self, node):
        val = node.value
        if isinstance(val, bytes):
            val = val.decode("latin-1")
        elif not isinstance(val, str) or node in self.docs:
            return
        for marker in SBPL_MARKERS:
            if marker in val:
                self.out.append("%s:%d: SBPL seatbelt profile (%s) composed outside fence.py" % (self.rel, node.lineno, marker))
                break
        if self.rel != RENDER_RELAY and (val in SANDBOX_EXEC_NAMES or val.endswith("/sandbox-exec")):
            self.out.append("%s:%d: sandbox-exec named outside fence.py" % (self.rel, node.lineno))
        if (self.has_http and val.strip().split(" ")[0] == "CONNECT"
                and not self.connect_line):
            self.connect_line = node.lineno

    def visit_Assign(self, node):
        if self.rel != RENDER_RELAY:
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "SANDBOX_EXEC":
                    self.out.append("%s:%d: SANDBOX_EXEC defined outside fence.py" % (self.rel, node.lineno))
        self.generic_visit(node)

    def visit_Call(self, node):
        fn = node.func
        func_name = self.funcs[-1] if self.funcs else None
        if isinstance(fn, ast.Attribute):
            if fn.attr in FENCE_ONLY_CALLS and (_is_fence_expr(fn.value) or fn.attr == "Proxy"):
                self.out.append("%s:%d: fence.%s() composed outside vendorbox.py and fence.py" % (self.rel, node.lineno, fn.attr))
            elif fn.attr == "profile" and _is_fence_expr(fn.value) and self.rel != RENDER_RELAY:
                self.out.append("%s:%d: fence.profile() called outside vendorbox.py, fence.py and renderrelay.py" % (self.rel, node.lineno))
            elif fn.attr == "Broker" and self.rel != RENDER_RELAY and not self.has_vb:
                self.out.append("%s:%d: renderrelay.Broker() called without vendorbox.Box" % (self.rel, node.lineno))
            elif fn.attr in ("mkdtemp", "TemporaryDirectory"):
                pref = _kw_value(node, "prefix")
                if pref and any(s in BOX_TEMP_PREFIXES for s in _string_values(pref)):
                    if not (self.rel == "modules/wharf-runs/node/node-up.py" and func_name == "codex_probe"):
                        self.out.append("%s:%d: box scratch temp folder composed outside vendorbox.py" % (self.rel, node.lineno))
        elif isinstance(fn, ast.Name) and fn.id == "Proxy":
            self.out.append("%s:%d: Proxy() called outside vendorbox.py and fence.py" % (self.rel, node.lineno))
        kind = _exec_kind(node, self.mods, self.fns)
        if kind:
            argv = _argv_node(node, kind)
            if argv is not None:
                self._check_exec_call(node, argv, func_name)
        elif isinstance(fn, ast.Name) and fn.id in self.wrappers and node.args and fn.id != func_name:
            self._check_exec_call(node, node.args[0], func_name)
        self.generic_visit(node)

    def _check_exec_call(self, call, argv, func_name):
        nodes = _resolve(argv, self.scopes)
        strs = set()
        for n in nodes:
            strs.update(_string_values(n))
        if self.rel != RENDER_RELAY and any(s in SANDBOX_EXEC_NAMES or s.endswith("/sandbox-exec") for s in strs):
            self.out.append("%s:%d: sandbox-exec started outside fence.py" % (self.rel, call.lineno))
        why = _vendor_turn_reason(self.rel, nodes, strs, func_name, self.scopes)
        if why:
            self.out.append("%s:%d: %s" % (self.rel, call.lineno, why))


def _flag_values(nodes, flag, scopes):
    """Every value given to FLAG (`FLAG v` or `FLAG=v`) in the lists and tuples among NODES, a Name resolved through
    SCOPES to its literal; None for a value that does not read as one literal string."""
    vals = []
    for node in nodes:
        for n in ast.walk(node):
            if not isinstance(n, (ast.List, ast.Tuple)):
                continue
            for i, e in enumerate(n.elts):
                if not (isinstance(e, ast.Constant) and isinstance(e.value, str)):
                    continue
                if e.value.startswith(flag + "="):
                    vals.append(e.value[len(flag) + 1:])
                elif e.value == flag:
                    nxt = n.elts[i + 1] if i + 1 < len(n.elts) else None
                    # a Name stands for every value its innermost scope assigns it, branch order aside
                    got = (next((sc[nxt.id] for sc in scopes if nxt.id in sc), []) or [None]
                           if isinstance(nxt, ast.Name) else [nxt])
                    vals.extend(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else None
                                for v in got)
    return vals


def _toolless(nodes, flag, scopes):
    """Whether every value FLAG is given among NODES is the literal '' (no value at all reads as not toolless)."""
    vals = _flag_values(nodes, flag, scopes)
    return bool(vals) and all(v == "" for v in vals)


def _vendor_turn_reason(rel, nodes, strs, func_name, scopes=({},)):
    """Reason, or None, if the argv NODES start a vendor CLI turn outside vendorbox.py and fence.py."""
    calls = set()
    for n in nodes:
        calls.update(_call_names(n))
    if rel == COUNCIL_PATH and strs & {"mcp", "features", "login"} and strs & {"list", "status"}:
        return "council listing started without vendorbox.listing()"
    has_codex = "codex" in strs or bool(calls & {"_bin", "codex_bin"})
    if has_codex and (strs & {"exec", "e", "review", "sandbox", "--approve-for-me", "--dangerously-bypass-approvals-and-sandbox", "regatta-fence"}):
        return "codex turn or sandbox started outside vendorbox.py"
    has_agy = "agy" in strs or bool(calls & {"agy_bin", "exe", "agy_argv"})
    is_agy_probe = rel == "modules/wharf-runs/bin/builder-host" and func_name in ("probe_ask", "probe_sandbox")
    if has_agy and not is_agy_probe and (strs & {"--input-format", "--dangerously-skip-permissions", "-p="}):
        return "agy turn started outside vendorbox.py"
    has_claude = "claude" in strs or bool(calls & {"claude_bin"})
    if has_claude and strs & {"-p", "--print"} and (rel, func_name) not in OWNER_SESSIONS:   # owner sessions: Claude only
        allowed = [v for f in ("--allowedTools", "--allowed-tools") for v in _flag_values(nodes, f, scopes)]
        if any(v != "" for v in allowed) or strs & {"--agent", "--agents", "user"}:
            return "claude arm turn started outside vendorbox.py"
        if _flag_values(nodes, "--tools", scopes) and not _toolless(nodes, "--tools", scopes):
            return "claude turn with tools started outside vendorbox.py"
    return None


def _check_shell(rel, text):
    """Flag seatbelt profiles, sandbox-exec, or vendor CLI turns in shell scripts."""
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        s = line.lstrip()
        if not s or s.startswith("#"):
            continue
        for marker in SBPL_MARKERS:
            if marker in s:
                out.append("%s:%d: SBPL seatbelt profile (%s) in shell outside fence.py" % (rel, i, marker))
                break
        if SH_SANDBOX_EXEC.search(s):
            out.append("%s:%d: sandbox-exec started in shell outside fence.py" % (rel, i))
        if SH_VENDOR_TURN.search(s):
            out.append("%s:%d: vendor CLI turn started in shell outside vendorbox.py" % (rel, i))
    return out


def _caller_missing(txt, required):
    """REQUIRED's names this caller's code (never its comments or strings) does not call: `Box` called on a name
    bound to vendorbox (`import vendorbox`, or a name assigned from it or from a `_vendorbox()` loader), each other
    name called as a method of anything but subprocess or os (under any alias)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(txt)
    except (SyntaxError, ValueError, RecursionError):
        return list(required)
    vb = {"vendorbox"} if any(isinstance(n, ast.Import) and any(a.name == "vendorbox" for a in n.names)
                              for n in ast.walk(tree)) else set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            v = n.value
            if (isinstance(v, ast.Name) and v.id == "vendorbox") or (
                    isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "_vendorbox"):
                vb.add(n.targets[0].id)
    plain = set(_aliases(tree)[0])   # subprocess and os under every name they are bound to
    seen = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            recv = n.func.value.id if isinstance(n.func.value, ast.Name) else None
            if n.func.attr == "Box":
                if recv in vb:
                    seen.add("Box")
            elif recv not in plain:
                seen.add(n.func.attr)
    return [tok for tok in required if tok not in seen]


def _check_callers_and_adapters(root):
    """Verify box callers use vendorbox, adapters keep argv/stream code, and core keeps neither."""
    out = []
    for rel, required in sorted(BOX_CALLERS.items()):
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            continue
        txt = open(p, encoding="utf-8", errors="replace").read()
        missing = _caller_missing(txt, required)
        if missing:
            out.append("%s:1: box caller no longer routes through vendorbox (%s)" % (rel, ", ".join(missing)))
    codex_p = os.path.join(root, CODEX_ADAPTER)
    if os.path.isfile(codex_p):
        txt = open(codex_p, encoding="utf-8", errors="replace").read()
        if "def _argv(" not in txt or '"turn.completed"' not in txt or "_add_usage" not in txt:
            out.append("%s:1: Codex adapter must keep argv builder and stream parsing" % CODEX_ADAPTER)
    agy_p = os.path.join(root, AGY_ADAPTER)
    if os.path.isfile(agy_p):
        txt = open(agy_p, encoding="utf-8", errors="replace").read()
        if "def _argv(" not in txt or '"step_update"' not in txt or '"result"' not in txt:
            out.append("%s:1: agy adapter must keep argv builder and stream parsing" % AGY_ADAPTER)
    for rel in sorted(ALLOWED_COMPOSE):
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            continue
        txt = "\n".join(ln for ln in open(p, encoding="utf-8", errors="replace").read().splitlines()
                        if not ln.lstrip().startswith("#"))
        for tok in ADAPTER_LEAKS:
            if tok in txt:
                out.append("%s:1: adapter CLI flag (%s) moved into %s" % (rel, tok, os.path.basename(rel)))
    return out


def lint(root):
    """List `<file>:<line>: <what>` findings under ROOT/modules, or [] when clean."""
    mods = os.path.join(root, "modules")
    if not os.path.isdir(mods):
        return ["%s: no modules/ folder" % root]
    out = []
    def walk_error(e):
        out.append("%s:1: not listed (%s), not judged" % (os.path.relpath(e.filename or mods, root), e.strerror))

    for d, dirs, files in os.walk(mods, onerror=walk_error):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if rel in ALLOWED_COMPOSE:
                continue
            try:
                raw = open(p, "rb").read()
            except OSError:
                out.append("%s:1: unreadable, not judged" % rel)
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                if code_kind(p, raw.decode("utf-8", "replace")):
                    out.append("%s:1: not UTF-8, not judged" % rel)
                continue
            kind = code_kind(p, text)
            if kind == "sh":
                out.extend(_check_shell(rel, text))
                continue
            if kind != "py" or not any(tok in text for tok in FAST_PY_TOKENS):
                continue
            try:
                with warnings.catch_warnings():   # 3.12+ prints SyntaxWarning for an invalid escape, into check's output
                    warnings.simplefilter("ignore")
                    tree = ast.parse(text, rel)
            except (SyntaxError, ValueError, RecursionError) as e:
                out.append("%s:%d: does not parse (%s), not judged" % (rel, getattr(e, "lineno", None) or 1,
                                                                       type(e).__name__))
                continue
            has_vb = "vendorbox" in text and not _caller_missing(text, ("Box",))
            has_http = any(k in text for k in HTTP_SERVER_NAMES)
            visitor = _LintVisitor(rel, has_vb, has_http, tree)
            visitor.visit(tree)
            if visitor.connect_line:
                visitor.out.append("%s:%d: HTTP CONNECT proxy composed outside fence.py" % (rel, visitor.connect_line))
            out.extend(visitor.out)
    out.extend(_check_callers_and_adapters(root))
    return sorted(out)


def main(argv):
    if len(argv) != 1 or argv[0].startswith("-"):
        print("usage: python3 vendorbox_lint.py <repo root>", file=sys.stderr)
        return 2
    hits = lint(argv[0])
    if hits:
        print("\n".join(hits))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
