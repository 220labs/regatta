"""The core's off-allowlist note, with required public dependencies checked too.

This is a static audit, never an import of the tools being judged. It resolves local
Python imports and literal module filenames (including shell sources and Python
heredocs) against Git's module inventory. It reads what a file runs as well: Python's
subprocess and os.exec calls, a script after `python3`, `bash`, `sh`, `zsh` or `node`, one
named by the script's own folder (`$(dirname "$0")/<name>`), and the code of `python3 -c`.
Outside its reach: computed filenames (an f-string's too, past its leading folder), a whole
command line Python hands to a shell as one string, what JavaScript requires, and a shell
variable that holds a tool's whole path (`S="$B/tool"`, then `"$S" keys` or `bash "$S"`): the
run is not followed back to the file, so such a miss shows only on the published tree. A
path handed to a function that is no loader, or read by `grep`, `sed` or `<`, is not read either; nor
is one Python binds by a tuple, a `for`, a class attribute, `+=` or a name set below the function that
uses it, an interpreter held in a shell variable, a tool run from a scratch copy of its module's folder,
or a script that JSON names (a hook's `command`).
An optional reference takes `# public-deps: optional — <reason>` on that line, or
the preceding line. The reason names the guard or fallback; every waiver is printed
for review. It excuses the references on that line, never every use of a private file.
"""
import ast
import bisect
import gc
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import warnings


OPTIONAL = re.compile(r"# public-deps: optional — (\S.*)")
LITERAL = re.compile(r"[\"']([A-Za-z0-9_.$/{}/-]+)[\"']")
TOOL_DIRS = ("bin", "libexec", "gate")
# a tool run by its path: `"$B/tool"` where a command starts, a `!`, `env` or assignments before it
BEFORE = (r"(?:^|[;|&({`]|\b(?:if|elif|while|until|then|do|else|exec|nohup|time|command|xargs|env(?:\s+-u\s*\w+|\s+-\w+)*|"
          r"timeout(?:\s+-\S+)*\s+[\w.]+)\b)[\s!]*")
RUNS_PATH = r"\"?(\$\{?\w+\}?/[\w./-]+)"
# read twice: `f=$(wrapper "$B/tool")` needs the first form, `f=$("$B/tool" "$T/x")` the second
RUN = [re.compile(BEFORE + r"(?:\w+=(?:\"[^\"]*\"|%s)\s+)*" % value + RUNS_PATH) for value in (r"\S*", r"'[^']*'|(?:(?!\$\()[^\s\"])*")]
ASSIGN = re.compile(r"(?:^|[;{(]|&&|\|\||\b(?:then|do|else)\b)\s*(?:(?:export|local|readonly)\s+)?(?=[A-Za-z_]\w*=)")
# what changes how the shell reads on: quotes, substitutions, comments, and a `<<WORD` that may open a heredoc
SHELL_TOKEN = re.compile(r"\\.|\$'(?:\\.|[^'\\])*'|[\"'`)}\n]|\$?\(\(|\$?\(|\$\{|(?:(?<=[\s;|&(])|^)#[^\n]*|<{3,}|"
                         r"<<-?[ \t]*(?:'(\w+)'|\"(\w+)\"|\\?([A-Za-z_]\w*))", re.S)
FILE_TEST = re.compile(r"\s*(!?)\s*\[\[?\s+(!?)\s*-[defsx]\s+(\S+)\s+\]\]?\s*;?\s*")
VAR_DIR = re.compile(r"\$\{?(\w+)\}?/")
RUNNERS = r"(?:/[\w./-]*/)?(?:python3|bash|sh|zsh|node)"   # by its name or its own path
READS = re.compile(r"(?:^|[;|&({` ])(?:source|\.|%s|cat|cmp|cp)\s" % RUNNERS)
DIRECT = re.compile(r"(?<![\w./-])(?:source|\.|%s|cat|cmp|cp)\s+([A-Za-z0-9_./-]+)" % RUNNERS)
SELF = r"(?:\$0|\$\{0\}|\$BASH_SOURCE|\$\{BASH_SOURCE(?:\[0\])?\})"
OWN_DIR = re.compile(r"\$\(\s*dirname\s+(?:--\s+)?(?:\"%s\"|%s)\s*\)|\$\{(?:0|BASH_SOURCE(?:\[0\])?)%%/\*\}" % (SELF, SELF))
PYTHON_C = re.compile(r"\bpython3?(?:\s+-[A-Za-z]+)*?\s+-[A-Za-z]*c\s+(?=[\"'])")
RUNS = {"run", "Popen", "call", "check_call", "check_output", "posix_spawn", "posix_spawnp",
        "execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe",
        "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp", "spawnvpe"}
LOADERS = {"SourceFileLoader", "load_source", "_load_source", "spec_from_file_location", "run_path"}
COPIES = {"copy", "copy2", "copyfile", "copytree"}
SPLICE = re.compile(r"(?:\"[^\"\n]*\"|'[^'\n]*'|\$\{?\w+\}?)(?=['\"])")   # `'…'"$B"'…'`: one word
# in a suite an exit that fails is the red run itself, so there it proves nothing; a tool may refuse politely
LEAVE = {False: r"\b(?:exit|return)\b", True: r"\b(?:exit\b(?!\s+[\"']?(?:[1-9]|\$))|return\b)"}
SKIP_LINE = {strict: re.compile(r"\s*(\[\[?\s+[^][;&|]*\]\]?)\s*\|\|\s*(?:%s|\{[^}]*%s)" % (leave, leave))
             for strict, leave in LEAVE.items()}
STRINGS = re.compile(r"\"(?:\\.|[^\"\\])*\"|'[^']*'")
MODULE_PATH = re.compile(r"(?<![\w/])modules/[A-Za-z0-9_./-]+")


def source(path):
    parts = PurePosixPath(path).parts
    return (path.endswith((".py", ".sh", ".zsh")) or len(parts) > 2 and parts[2] in
            ("bin", "libexec", "gate", "hooks")) and not path.endswith((".md", ".json", ".c"))


def quoted(text, at):
    """The quoted shell word at AT without its quotes, and where it ends; unclosed, its first line and None."""
    out, start = [], at
    while True:
        quote, at = text[at], at + 1
        while at < len(text) and text[at] != quote:
            if quote == '"' and text[at] == "\\" and at + 1 < len(text):
                at += 1
                out.append("" if text[at] == "\n" else text[at] if text[at] in "\"\\$`" else "\\" + text[at])
            else:
                out.append(text[at])
            at += 1
        if at >= len(text):
            return text[start + 1:].split("\n", 1)[0], None
        at += 1
        more = SPLICE.match(text, at)
        if not more:
            return "".join(out), at
        out.append(more.group(0).strip("\"'"))
        at = more.end()


def word_end(line, at):
    """Where the shell word at AT ends, its quotes and `$(…)` taken whole."""
    stack = []
    while at < len(line):
        c = line[at]
        if c == "\\":
            at += 1
        elif c == '"':
            if stack and stack[-1] == '"':
                stack.pop()
            else:
                stack.append('"')
        elif c == "'" and (not stack or stack[-1] != '"'):
            close = line.find("'", at + 1)
            at = close if close > 0 else len(line)
        elif line.startswith("$(", at):
            stack.append(")")
            at += 1
        elif c == ")" and stack and stack[-1] == ")":
            stack.pop()
        elif not stack and (c.isspace() or c in ";|&)"):
            break
        at += 1
    return min(at, len(line))


def heredocs(text):
    """{row: (the text before `<<`, its body's first row, its terminator's row)} for each row that opens a heredoc.

    A `<<WORD` inside quotes opens none, over as many lines as the quotes run; one in a `$(…)` inside them does.
    With no terminator it was none either."""
    lines, out, stack, waiting, at, row = text.split("\n"), {}, [], [], 0, 0
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)
    while True:
        m = SHELL_TOKEN.search(text, at)
        if not m:
            return out
        token, at, top = m.group(0), m.end(), stack[-1] if stack else ""
        if token == "\n" or token == "\\\n":
            row = bisect.bisect_right(starts, m.end()) - 1
            first = row
            for word, before in waiting if token == "\n" else ():
                end = next((i for i in range(row, len(lines)) if lines[i].strip() == word), None)
                if end is not None:
                    out.setdefault(first - 1, (before, first, end))
                    out[first - 1] = (*out[first - 1][:2], end)
                    row = end + 1
            if token == "\n":
                waiting = []
            if row > first:
                if row >= len(lines):
                    return out
                at = starts[row]
        elif token[0] == "\\":
            pass
        elif token == '"':
            stack.pop() if top == '"' else stack.append('"')
        elif token in ("$(", "$((", "${"):
            stack.append({"$(": ")", "$((": "))", "${": "}"}[token])
        elif token == "`":
            stack.pop() if top == "`" else stack.append("`")
        elif token == "}":
            if top == "}":
                stack.pop()
        elif top == '"':
            at = m.start() + 1   # text: a `(` or `#` here means nothing, and what follows it is read on its own
        elif token == "'":
            if not (top == "}" and '"' in stack):   # in `"${x:-it's}"` it is a letter
                close = text.find("'", at)
                at = close + 1 if close >= 0 else len(text)
        elif token == ")":
            if top == "))" and text.startswith(")", at):
                stack.pop()
                at += 1
            elif top == ")":
                stack.pop()
        elif token in ("(", "((") and top != "}":
            stack.append(")" if token == "(" else "))")
        elif token.startswith("#") and top in ("}", "))"):
            at = m.start() + 1
        elif token.startswith("<<") and not token.startswith("<<<") and top not in ("}", "))"):
            begin = text.rfind("\n", 0, m.start()) + 1
            waiting.append((m.group(1) or m.group(2) or m.group(3), text[begin:m.start()]))


def assignments(line):
    """(name, value, inside a `(`) for each assignment that outlives its own command."""
    for m in ASSIGN.finditer(line):
        at, kept, before = m.end(), [], line[:m.end()]
        while True:
            name = re.compile(r"([A-Za-z_]\w*)=").match(line, at)
            if not name:
                break
            end = word_end(line, name.end())
            kept.append((name.group(1), line[name.end():end], before.count("(") > before.count(")")))
            at = end + len(line[end:]) - len(line[end:].lstrip())
        if at >= len(line) or line[at] in ";|&)}#" or re.search(r"\b(?:export|local|readonly)\s+$", before):
            yield from kept


def leaves_branch(line, strict):
    """An `exit` or `return` that is a statement of the branch itself: none after `||` or `&&`, in `(…)`, a case arm or quotes."""
    line = STRINGS.sub(lambda m: m.group(0) if re.fullmatch(r"[\"'][\w$?{}]*[\"']", m.group(0)) else '""', line)
    line = re.sub(r"(?:\|\||&&)\s*\{[^}]*\}|\([^()]*\)", "", line)
    return ";;" not in line and bool(re.search(r"(?:^|[;{]|\bthen\b)\s*" + LEAVE[strict], line))


def suffix_index(files):
    suffixes = {}
    for target in files:
        parts = PurePosixPath(target).parts
        for n in range(1, len(parts) + 1):
            suffixes.setdefault("/".join(parts[-n:]), set()).add(target)
    return suffixes


def references(path, text, files, suffixes=None):
    """(line, target) references, conservatively including literal fixture paths.

    A sibling wins, then the module's own Python file, then an unambiguous peer. An import that both a
    sibling and one library file answer names both: which one runs is `sys.path`'s order.
    External library imports and bare values that name several files are not edges.
    """
    here = PurePosixPath(path).parent
    module = PurePosixPath(*PurePosixPath(path).parts[:2])
    suffixes = suffix_index(files) if suffixes is None else suffixes
    strict = "tests" in here.parts[2:3]

    def named(word, importing=False, joined=False):
        if importing:
            word = word.replace(".", "/")
            words = [word + ".py", word + "/__init__.py"]
        else:
            bare = re.sub(r"^\$\{?\w+\}?/", "", word)
            joined, word = joined or bare != word, bare
            if "/" not in word and not re.search(r"\.\w+$" if joined else r"\.(py|sh|json|tsv|c)$", word):
                # a command/key/value is no literal filename; joined to a folder (`$B/tool`, `HERE / "tool"`) it is
                # one, and names the module's own extensionless tool
                return {p for p in ("%s/%s/%s" % (module, d, word) for d in TOOL_DIRS) if p in files} if joined else set()
            words = [word]
        found = set()
        for name in words:
            sibling = os.path.normpath(str(here / name))
            if joined and name.startswith("../") and sibling not in files:   # `$M/../peer/…`, $M the module's root
                sibling = os.path.normpath(str(module / name))
            candidates = suffixes.get(name, set())
            own = {p for p in candidates if p.startswith(str(module) + "/")}
            libraries = {p for p in own if PurePosixPath(p).parts[2] in ("lib", "hooks", "bin", "libexec")}
            if importing and len(libraries) == 1:
                found.update(libraries)
                if sibling in files and sibling != path and not path.endswith((".sh", ".zsh")):
                    found.add(sibling)
            elif sibling in files:
                found.add(sibling)
            elif len(own) == 1:
                found.update(own)
            elif len(candidates) == 1 and (importing or "/" in name or name.endswith((".py", ".sh", ".c"))):
                found.update(candidates)
        return found

    out = set()

    def literals(node, bindings=None):
        found, todo = set(), [node]
        while todo:
            value = todo.pop()
            if isinstance(value, ast.JoinedStr):   # `f"{HERE}/tool"` is a path under a folder; other fields are computed
                parts = value.values
                if len(parts) == 2 and isinstance(parts[0], ast.FormattedValue) and isinstance(parts[1], ast.Constant) \
                        and str(parts[1].value).startswith("/"):
                    found.update(named("$_" + parts[1].value))
                todo.extend(p.value for p in parts if isinstance(p, ast.FormattedValue))
                continue
            if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Div):   # `MODS / "peer" / "bin" / "tool"` whole
                chain, left = [], value
                while isinstance(left, ast.BinOp) and isinstance(left.op, ast.Div) and isinstance(left.right, ast.Constant) \
                        and isinstance(left.right.value, str):
                    chain.insert(0, left.right.value)
                    left = left.left
                if chain:   # a folder on the way is no tool of its name
                    found.update(named("/".join(chain), joined=True), *(named(part) for part in chain))
                    todo.append(left)
                    continue
            todo.extend(ast.iter_child_nodes(value))
            tail = None
            if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
                tail = value.right
            elif isinstance(value, ast.BinOp) and isinstance(value.op, ast.Mod) and isinstance(value.left, ast.Constant) \
                    and str(value.left.value).startswith("%s/"):
                found.update(named("$_" + str(value.left.value)[2:]))
            elif isinstance(value, ast.Call) and value.args and (
                    isinstance(value.func, ast.Attribute) and value.func.attr in ("joinpath", "with_name") or
                    ast.unparse(value.func) == "os.path.join"):
                parts = [a.value for a in value.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                if parts and isinstance(value.args[-1], ast.Constant):
                    found.update(named("/".join(parts), joined=True))
            if isinstance(tail, ast.Constant) and str(tail.value).startswith("/"):
                found.update(named("$_" + tail.value))
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                found.update(named(value.value))
            elif isinstance(value, ast.Name):
                found.update((bindings or {}).get(value.id, ()))
        return found

    def python(code, offset=0, sure=False, proven=frozenset(), last=None):
        """A script, a heredoc's body or `-c` code; PROVEN are files a test around it shows are here,
        LAST the line its text ends on (a `\\n` written inside one line starts no line of the file). SURE: python runs it, so one that does not parse as it stands is read with its
        shell words filled in, else by its import lines."""
        def put(n, targets):
            out.update((n if last is None else min(n, last), p) for p in targets)

        try:
            tree = ast.parse(code)
        except SyntaxError:
            if not sure:
                return
            try:
                tree = ast.parse(re.sub(r"\$\{?\w+\}?", "_", code))
            except SyntaxError:
                for n, line in ((n, part) for n, whole in enumerate(code.splitlines(), 1) for part in whole.split(";")):
                    m = re.match(r"\s*(?:import\s+([\w., ]+)|from\s+([\w.]+)\s+import\b)", line)
                    for word in re.split(r",\s*", m.group(1) or m.group(2)) if m else ():
                        if word.split():
                            put(offset + n, named(word.split()[0], importing=True) - proven)
                return

        def called(node):
            return node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""

        def targets(node):
            return node.targets if isinstance(node, ast.Assign) else [node.target]

        # the file's own loaders: a function that hands a parameter to one, unless it copes with an absent file itself
        wrappers = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                given = {a.arg for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]} - {"self", "cls"}
                inner = [c for c in ast.walk(node) if isinstance(c, (ast.Call, ast.Try))]
                if any(isinstance(c, ast.Call) and called(c) in LOADERS for c in inner) and given and not any(
                        isinstance(c, ast.Try) and c.handlers or
                        isinstance(c, ast.Call) and called(c) in ("is_file", "isfile", "exists") for c in inner):
                    wrappers.add(node.name)

        def scratch(node, bindings):
            return any(isinstance(v, ast.Name) and (v.id == "T" or v.id in bindings.get("scratch:", ())) for v in ast.walk(node))

        def real(node, bindings):
            """The files NODE names, none where it lies under a scratch folder."""
            return set() if scratch(node, bindings) else literals(node, bindings)

        def command(node, bindings):
            """A command's files: (its program's, those of the words after it)."""
            if isinstance(node, (ast.List, ast.Tuple)):
                return (real(node.elts[0], bindings) if node.elts else set(),
                        set().union(*(real(w, bindings) for w in node.elts[1:])))
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and not isinstance(node.right, ast.Constant):
                program, rest = command(node.left, bindings)
                return program, rest | real(node.right, bindings)
            if isinstance(node, ast.Name) and "command:" + node.id in bindings:
                return bindings["command:" + node.id]
            return real(node, bindings), set()

        def presence(test, bindings):
            """The files TEST proves are here: (where it holds, where it does not)."""
            none = frozenset()
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                return presence(test.operand, bindings)[::-1]
            if isinstance(test, ast.BoolOp):
                sides = [presence(v, bindings) for v in test.values]
                return (none.union(*(s[0] for s in sides)), none) if isinstance(test.op, ast.And) else \
                    (none, none.union(*(s[1] for s in sides)))
            if isinstance(test, ast.Name):
                return frozenset(bindings.get("present:" + test.id, ())), none
            if isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute):
                if test.func.attr in ("exists", "isfile") and test.args and ast.unparse(test.func.value) == "os.path":
                    return frozenset(literals(test.args[0], bindings)), none
                if test.func.attr in ("exists", "is_file"):
                    return frozenset(literals(test.func.value, bindings)), none
            return none, none

        def skips(node, guarded, fallback, bindings):
            checked = set()
            for deco in getattr(node, "decorator_list", ()):
                visit(deco, guarded, fallback, bindings)
                if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.args and \
                        deco.func.attr in ("skipUnless", "skipIf"):
                    checked.update(presence(deco.args[0], bindings)[deco.func.attr == "skipIf"])
            return checked

        def leaves(s):
            if strict and (isinstance(s, ast.Raise) and "SkipTest" not in ast.unparse(s) or isinstance(s, ast.Expr) and fails(s.value)):
                return False
            return isinstance(s, (ast.Return, ast.Raise, ast.Continue, ast.Break)) or isinstance(s, ast.Expr) and \
                isinstance(s.value, ast.Call) and isinstance(s.value.func, ast.Attribute) and \
                (s.value.func.attr == "skipTest" or ast.unparse(s.value.func) == "sys.exit")

        def fails(node):
            return isinstance(node, ast.Raise) or isinstance(node, ast.Call) and bool(node.args) and \
                ast.unparse(node.func) in ("sys.exit", "exit", "os._exit") and \
                not (isinstance(node.args[0], ast.Constant) and node.args[0].value in (0, None))

        def block(body, guarded, fallback, bindings):
            """Statements in order: `if not <file is here>: <leave>` guards what follows it."""
            for child in body:
                visit(child, guarded, fallback, bindings)
                if isinstance(child, ast.If) and any(leaves(s) for s in child.body):
                    guarded = guarded | presence(child.test, bindings)[1]
                    test = child.test.operand if isinstance(child.test, ast.UnaryOp) and isinstance(child.test.op, ast.Not) else None
                    if isinstance(test, ast.Name) and bindings.get("optional:" + test.id):
                        guarded = guarded | literals(test, bindings)

        def visit(node, guarded=frozenset(), fallback=frozenset(), bindings=None):
            bindings = {} if bindings is None else bindings
            n = offset + getattr(node, "lineno", 1)
            found = set()
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value:
                value, present = literals(node.value, bindings), presence(node.value, bindings)[0]
                under_scratch = scratch(node.value, bindings)
                for target in targets(node):
                    if isinstance(target, ast.Name):
                        held = bindings.get("scratch:", frozenset())   # a function's copy of BINDINGS keeps its own
                        bindings["scratch:"] = held | {target.id} if under_scratch else held - {target.id}
                        bindings.pop("command:" + target.id, None)
                        if isinstance(node.value, (ast.List, ast.Tuple, ast.BinOp)):
                            bindings["command:" + target.id] = command(node.value, bindings)
                        bindings[target.id], bindings["present:" + target.id] = value, present
                        provider = node.value
                        if isinstance(provider, ast.BoolOp) and isinstance(provider.op, ast.Or) and len(provider.values) == 2 and \
                                isinstance(provider.values[0], ast.Name) and provider.values[0].id == target.id:
                            provider = provider.values[1]
                        optional = isinstance(provider, ast.Call) and isinstance(provider.func, ast.Attribute) and \
                            isinstance(provider.func.value, ast.Name) and provider.func.value.id == "common" and \
                            provider.func.attr in ("tool", "module_path")
                        bindings["optional:" + target.id] = value if optional else set()
            if isinstance(node, ast.Try):
                catches = {v.id for h in node.handlers if h.type and not any(fails(c) for c in ast.walk(h))
                           for v in ast.walk(h.type) if isinstance(v, ast.Name)}
                handled = {kind for kind, names in (("import", {"ImportError", "ModuleNotFoundError", "Exception"}),
                                                    ("read", {"OSError", "FileNotFoundError", "Exception"})) if catches & names}
                block(node.body, guarded, fallback | handled, bindings)
                for child in [*node.handlers, *node.orelse, *node.finalbody]:
                    visit(child, guarded, fallback, bindings)
                return
            if isinstance(node, ast.If):
                here_if, here_else = presence(node.test, bindings)
                visit(node.test, guarded, fallback, bindings)
                block(node.body, guarded | here_if, fallback, bindings)
                block(node.orelse, guarded | here_else, fallback, bindings)
                return
            if isinstance(node, ast.IfExp):
                here_if, here_else = presence(node.test, bindings)
                visit(node.test, guarded, fallback, bindings)
                visit(node.body, guarded | here_if, fallback, bindings)
                visit(node.orelse, guarded | here_else, fallback, bindings)
                return
            if isinstance(node, ast.BoolOp):
                for value in node.values:
                    visit(value, guarded, fallback, bindings)
                    guarded = guarded | presence(value, bindings)[isinstance(node.op, ast.Or)]
                return
            if isinstance(node, (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
                for child in ast.iter_child_nodes(node):
                    if not isinstance(child, ast.stmt):
                        visit(child, guarded, fallback, bindings)
                block(node.body, guarded, fallback, bindings)
                block(getattr(node, "orelse", ()), guarded, fallback, bindings)
                return
            if isinstance(node, ast.Module):
                return block(node.body, guarded, fallback, bindings)
            if isinstance(node, ast.ClassDef):
                # A skip decorator covers the methods alone: the class's own body runs at its definition.
                skipped = skips(node, guarded, fallback, bindings)
                for child in node.body:
                    visit(child, guarded | skipped if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else guarded,
                          fallback, bindings)
                return
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                # Defaults and decorators execute now; the function's body executes
                # later, outside a try around its definition.
                visit(node.args, guarded, fallback, bindings)
                scope_guards = guarded | skips(node, guarded, fallback, bindings)
                return block([node.body] if isinstance(node, ast.Lambda) else node.body, scope_guards, frozenset(), dict(bindings))
            if isinstance(node, ast.Import) and "import" not in fallback:
                found = {p for alias in node.names for p in named(alias.name, importing=True)}
            elif isinstance(node, ast.ImportFrom) and "import" not in fallback:
                found = {p for word in [*([node.module] if node.module else []),
                                        *((node.module + "." if node.module else "") + a.name for a in node.names)]
                         for p in named(word, importing=True)}
            elif isinstance(node, ast.Call):
                func = called(node)
                if "import" not in fallback and func in ("import_module", "__import__") and node.args and \
                        isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    found = named(node.args[0].value.lstrip("."), importing=True)
                if "read" not in fallback and (func in ("read_text", "read_bytes", "open", "load") or func in LOADERS or func in wrappers):
                    mode = [k.value for k in node.keywords if k.arg == "mode"] + node.args[isinstance(node.func, ast.Name):][:1]
                    if func != "open" or not any(isinstance(m, ast.Constant) and re.fullmatch(r"[wax][bt+]*", str(m.value)) for m in mode):
                        for part in [*([node.func.value] if isinstance(node.func, ast.Attribute) else []), *node.args,
                                     *(k.value for k in node.keywords)]:
                            found = found | real(part, bindings)
                            if func in wrappers and isinstance(part, ast.Constant) and isinstance(part.value, str):
                                found = found | named(part.value, joined=True)   # `load_bin("tool")`: the folder is the helper's
                if func in COPIES and "read" not in fallback and node.args and ast.unparse(node.func).startswith(("shutil.", "copy")):
                    found = found | real(node.args[0], bindings)
                if func in RUNS:   # what it runs, never its `env=` or `cwd=`
                    for given in [*node.args, *(k.value for k in node.keywords if k.arg == "args")]:
                        program, rest = command(given, bindings)
                        # a handler meets the program itself missing; a script missing under `python3` raises nothing
                        found = found | rest | (set() if "read" in fallback else program)
                        words = given.elts if isinstance(given, (ast.List, ast.Tuple)) else ()
                        for flag, word in zip(words, words[1:]):
                            if isinstance(flag, ast.Constant) and flag.value == "-c" and isinstance(word, ast.Constant) \
                                    and isinstance(word.value, str):
                                python(word.value, offset + word.lineno - 1, True, guarded, offset + word.end_lineno)
            put(n, found - guarded)
            for child in ast.iter_child_nodes(node):
                visit(child, guarded, fallback, bindings)
        visit(tree, frozenset(proven))

    def shell(lines):
        whole, starts = "\n".join(lines), [0]
        for line in lines:
            starts.append(starts[-1] + len(line) + 1)
        fixtures, guards, scopes, at = {"T", "TMPDIR"}, [], [], 0
        bodies = heredocs(whole)
        here_for_good, shift = set(), {}   # the files a skip proved; how much of a line is read already

        def under(word, names):
            m = VAR_DIR.match(word)
            return bool(m) and m.group(1) in names

        def words_of(value, names):
            clean = LITERAL.sub(lambda m: '""' if under(m.group(1), names) else m.group(0), value)
            raw = re.findall(r"(?:\$\{?\w+\}?/|\.\.?/)[A-Za-z0-9_./-]+", clean)
            direct = DIRECT.findall(clean)
            return [*LITERAL.findall(clean), *MODULE_PATH.findall(clean), *raw, *direct]

        def tested(condition, names):
            """The files a condition's `[ -f … ]` tests prove are here: (where it holds, where it does not)."""
            sides = []
            for part in re.split(r"&&|\|\|", condition):
                m = FILE_TEST.fullmatch(part)
                found = {p for w in words_of(m.group(3), names) for p in named(w)} if m else set()
                sides.append((set(), found) if m and bool(m.group(1)) != bool(m.group(2)) else (found, set()))
            both, either = "&&" in condition, "||" in condition
            return (set() if either else set().union(*(s[0] for s in sides)),
                    set() if both else set().union(*(s[1] for s in sides)))

        def pieces(line, names):
            """LINE cut where a `[ -f x ] && …` guards the rest of its own command: (text, the files proven there)."""
            m = re.search(r"(?:^|[;{(]|\b(?:then|do|else))\s*(!?\s*\[\[?\s+[^][;&|]*\]\]?)\s*&&", line)
            if not m:
                return [(line, set())]
            end = re.search(r";|\|\|", line[m.end():])
            cut = m.end() + end.start() if end else len(line)
            return [(line[:m.end()], set()), (line[m.end():cut], tested(m.group(1), names)[0]), *pieces(line[cut:], names)]

        while at < len(lines):
            start = shift.pop(at, 0)
            line, n = lines[at][start:], at + 1
            at += 1
            if line.lstrip().startswith("#"):
                continue
            inline = []
            for m in PYTHON_C.finditer(line):
                code, end = quoted(whole, starts[n - 1] + start + m.end())
                inline.append(code)
                row = bisect.bisect_right(starts, end) - 1 if end else 0
                if row >= at:   # its lines are Python's, never the shell's: go on where the word ends
                    at, shift = row, {row: end - starts[row]}
                    break
            line = re.sub(r'"(\$\{?\w+\}?)"/', r"\1/", OWN_DIR.sub("$_", line))   # `"$B"/tool` is `$B/tool`
            # a function or a subshell keeps its assignments to itself, over its lines or inside this one
            opens = re.match(r"\s*(?:function\s+)?[\w-]+\s*\(\)\s*[{(]|\s*\((?!\()", line)
            closed = opens and line.count("{") + line.count("(") <= line.count("}") + line.count(")")
            if opens and not closed:
                scopes.append((re.match(r"\s*", line).group(0) + (")" if opens.group(0)[-1] == "(" else "}"),
                               set(fixtures), set(here_for_good), [(g, set(g[0]), g[3]) for g in guards]))
            names = set(fixtures)
            for name, value, inside in assignments(line):
                fixture = name in ("T", "TMPDIR") or "mktemp" in value or not names.isdisjoint(
                    re.findall(r"\$\{?(\w+)\}?(?:/|[\"\s]|$)", value))
                for held in (names,) if closed or inside else (names, fixtures):
                    (held.add if fixture else held.discard)(name)
            plain = STRINGS.sub('""', line)
            loops = 0 if closed else len(re.findall(r"(?:^|;)\s*do\b", plain)) - len(re.findall(r"(?:^|[;&}])\s*done\b", plain))
            if loops > 0:   # a loop may run no turn, so what its body proves ends with it
                guards.append([set(), set(), set(), False, True])
            elif loops < 0 and guards and guards[-1][4]:
                guards.pop()
            branch = re.match(r"\s*(if|elif|else)\b(.*)", line)
            if branch and branch.group(1) == "if" and not re.search(r"\bthen\b", " ".join([line, *lines[n:n + 5]])) or \
                    re.match(r"\s*(?:el)?if\b.*[:{]\s*$|\s*else\s*:", line):
                branch = None   # another language's, in a quoted block
            while guards and guards[-1][4] and (branch and branch.group(1) != "if"):
                guards.pop()   # a loop whose `done` was not read as one
            if branch and (branch.group(1) == "if" or guards):
                here, absent = tested(re.split(r"\bthen\b", branch.group(2))[0], names) if branch.group(1) != "else" else (set(), set())
                before = set() if branch.group(1) == "if" else guards.pop()[1]
                guards.append([before | here, before | absent, absent if branch.group(1) == "if" else set(), False, False])
            if guards and leaves_branch(line, strict):
                guards[-1][3] = True
            skip = SKIP_LINE[strict].match(line)
            guarded = here_for_good.union(*(g[0] for g in guards))
            if skip:
                (guards[-1][0] if guards else here_for_good).update(tested(skip.group(1), names)[0])
            # Only commands that read another script/file. Tests of presence and
            # data strings are not reads of their named file.
            for piece, proven in pieces(line, names):
                found = [w for form in RUN for w in form.findall(piece) if not under(w, names)]
                if READS.search(piece):
                    found += words_of(piece, names)   # a tool after `python3` or `cp` is one of these words
                out.update((n, p) for word in found for p in named(word) - guarded - proven)
            for code in inline:
                python(code, n - 1, sure=True, proven=guarded)
            if re.search(r"(?:^|;)\s*fi\b", line) and guards:
                while len(guards) > 1 and guards[-1][4]:
                    guards.pop()
                _, _, absent, left, _ = guards.pop()   # `if [ ! -f x ]; then …; exit 0; fi`: for the block around it alone
                (guards[-1][0] if guards else here_for_good).update(absent if left else ())
            if scopes and line.rstrip().startswith(scopes[-1][0]):
                _, fixtures, here_for_good, held = scopes.pop()
                for frame, proven, left in held:   # nor does a skip or an exit in it prove anything for the block around it
                    frame[0], frame[3] = proven, left
            if n - 1 in bodies and at == n:   # `at` further on: a `python3 -c` word took the lines after this one
                before, first, end = bodies[n - 1]
                python("\n".join(lines[first:end]), first, sure=bool(re.search(r"\bpython3?\b", before)), proven=guarded)
                at = end + 1

    try:   # a short shell script can be Python too: its name or first line says which it is
        if path.endswith(".sh") or re.match(r"#!.*\b(?:ba|z)?sh\b", text):
            raise SyntaxError
        ast.parse(text)
    except SyntaxError:
        shell(text.splitlines())
    else:
        python(text)
    return sorted(out)


def audit(root, files, allow):
    """Findings and reviewed optional references. An unread source is a finding."""
    bad, optional = [], []
    suffixes = suffix_index(files)
    off = [PurePosixPath(p) for p in files - allow]
    # how `references` can meet an unlisted file: by its bare name (one with an ending, or an extensionless tool), by a
    # path that holds its folder too, or by an import
    bare = {q.name for q in off if q.suffix}
    paths = {"/".join(q.parts[-2:]) for q in off if q.name not in bare}
    imports = {q.parent.name if q.name == "__init__.py" else q.stem for q in off if q.suffix == ".py"}
    tools = {q.name for q in off if not q.suffix and q.parts[2] in TOOL_DIRS}

    def names_one(text):
        return not (bare.isdisjoint(re.findall(r"[\w-][\w.-]*", text)) and
                    tools.isdisjoint(re.findall(r"[\"'/]([\w-]+)", text)) and
                    imports.isdisjoint(re.findall(r"\w+", " ".join(re.findall(
                        r"(?m)(?:^|[;:({\"']|\\n)\s*(?:from\s+[\w.]+\s+import\s*\([^)]*\)|(?:import|from)\b.*)|(?:import_module|__import__)\(.*",
                        text)))) and
                    not any(w in text for w in paths))

    for path in sorted(allow & files):
        if not source(path):   # a script by its first line alone, or no script
            try:
                with open(root / path, "rb") as fh:
                    if path.endswith((".md", ".json", ".c")) or not re.match(rb"#!.*\b(?:(?:ba|z)?sh|python)", fh.read(80)):
                        continue
            except OSError:
                pass   # read again, and named, below
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as e:
            bad.append("%s: source does not read (%s)" % (path, e))
            continue
        if not names_one(text):
            continue   # nothing to parse for
        lines = text.splitlines()
        if path.endswith(".py") or lines and re.match(r"#!.*\bpython", lines[0]):
            try:
                ast.parse(text)
            except SyntaxError as e:
                bad.append("%s: source does not parse (%s)" % (path, e))
                continue
        for n, target in references(path, text, files, suffixes):
            if target in allow:
                continue
            reason = OPTIONAL.search(lines[n - 1]) or (OPTIONAL.search(lines[n - 2])
                     if n > 1 and lines[n - 2].lstrip().startswith("#") else None)
            row = "%s:%d -> %s" % (path, n, target)
            if reason:
                optional.append(row + " — " + reason.group(1))
            else:
                bad.append(row + " is not on .helloworld/allowlist.txt: list it, guard the use by its presence, "
                           "or say why it is optional (`# public-deps: optional — <reason>`)")
    return bad, optional


def main(argv):
    gc.disable()   # a short run over big syntax trees: collecting them took half its time
    warnings.simplefilter("ignore", SyntaxWarning)   # an escape in a scanned heredoc is that file's matter
    root = Path(argv[0]) if argv else Path(__file__).resolve().parents[3]
    conf = root / ".helloworld/allowlist.txt"
    if not conf.is_file():
        print("SKIP no .helloworld/allowlist.txt in this tree (the public twin has none)")
        return 0
    try:
        tracked = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "modules"],
                                 capture_output=True, check=True).stdout.decode("utf-8").split("\0")
        files = set(tracked) - {""}
        allow = {s.strip() for s in conf.read_text(encoding="utf-8").splitlines()
                 if s.strip() and not s.lstrip().startswith("#")}
        bad, optional = audit(root, files, allow)
    except (OSError, UnicodeError, subprocess.CalledProcessError) as e:
        print("BROKEN public module inventory does not read (%s)" % e)
        return 1
    off = sorted(files - allow)
    print("COUNT %d of %d module files not yet public" % (len(off), len(files)))
    for p in off:
        print("OFF " + p)
    for row in optional:
        print("OPTIONAL " + row)
    for row in bad:
        print("BROKEN " + row)
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
