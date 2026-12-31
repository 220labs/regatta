"""qualitylib — wharf's quality gate: a diff ratchet against a change's base, the trap lint, and the trap-bullet rule.

bin/quality is the command; this file holds what it counts and how. Built in code-quality S2 (2026-11-10)
from the design's three prototypes (docs/code-quality-2026-11-09/scripts/ratchet_diff.py, cq_metrics.py,
cq_lint.py and prototype/quality-lint.py) and both lints' 19 rules. Standard library only, Python 3.9+.

The ratchet: eleven metrics, each a plain count, summed over the files a change touched under modules/ at
the merge base and at HEAD, so code moved between files is neutral. A metric in FAIL_METRICS that rose
fails; one in REPORT_METRICS prints a WARN line and passes (the staged set, the design's "The gate").
`new-giant`, a code file crossing GIANT lines for the first time, fails on its own.

The lint: RULES below, each naming the trap it stops by its lead words (the Traps list is not numbered; its
bullets live in `.claude/rules/traps-*.md` since traps-scoped, 2026-12-08, which AGENTS.md's Traps index names). Every rule bar `cut-c` (advisory: it over-matches on ASCII) is hard: an unwaived hit in a file
the run reads fails.

ruff and shellcheck (code-quality S3): pinned binaries, run, never imported (the section below, and
settings/tools.json); ruff's select over every Python file under modules/, shellcheck's errors and SC2319 as a
per-file ratchet on a change's shell files.

A legitimate exception is a marker on the line, `# cq: <metric or rule> <a reason of three words or
more>`: on the offending line (a call's marker on any of its lines, a long function's on its def line), or
anywhere in the file for a whole-file finding (`giant`, `new-giant`, `unset-pair`, `registry-fails-open`).
A marked occurrence is not counted; each new marker prints as a WAIVER line for the landing review, and
one naming nothing this file knows, or with a shorter reason, fails.
"""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import io
import tempfile
import textwrap
import threading
import tokenize

GIANT = 3000
LONG_FN = 100
HELPERS = ("check", "has", "rm_own", "sedi", "dateat")
GIT_TIMEOUT = 60

# name: (criterion, what one unit is)
METRICS = {
    "broad-except": ("error handling", "an `except Exception`/`BaseException`/bare handler outside tests"),
    "broad-silent": ("error handling", "a broad handler whose body is only pass/continue/..., outside tests"),
    "silent-handler": ("error handling", "a handler of any type whose body is only pass/continue/..., outside tests"),
    "no-timeout": ("error handling", "a subprocess.run/check_output/check_call/call without timeout=, outside tests"),
    "load-module": ("portability", "a load_module() call on a loader, anywhere (Python 3.15 removed it)"),
    "path-load": ("structure", "a loader's exec_module call or a sys.path insert, outside tests"),
    "long-function": ("readability", "a function over %d lines, outside tests" % LONG_FN),
    "giant": ("structure", "a line beyond %d in a code file outside tests" % GIANT),
    "unannotated": ("types", "a function not fully annotated, outside tests"),
    "pasted-helper": ("duplication", "a suite defining its own check/has/rm_own/sedi/dateat"),
    "git-wrapper": ("duplication", "a def git() or git() { } outside tests"),
}
# The staged sets (the design's "The gate"): what fails today, and what is reported until its step
# (pasted-helper since S6, load-module until S5, an existing giant's growth until its split).
FAIL_METRICS = ("broad-except", "broad-silent", "no-timeout", "long-function", "path-load", "git-wrapper", "pasted-helper")
REPORT_METRICS = ("silent-handler", "giant", "unannotated", "load-module")
SUITE_LIB = "modules/regatta/tests/lib/suite.sh"
WHOLE_FILE = {"giant", "new-giant", "unset-pair", "registry-fails-open"}
# the texts load-module and path-load count, spelled in pieces so this file counts none of its own
LOAD_MODULE = ".load_" "module("
PATH_LOAD = ("exec_" "module(", "sys.path." "insert(")

# rule: the trap it stops (AGENTS.md's Traps, since traps-scoped the `.claude/rules/traps-*.md` files), by its lead words (the draft's `(no trap yet)` for the two 3.9 rules)
RULES = {
    "sed-i": "Traps: `sed -i` with an empty suffix passes on the Macs and fails CI",
    "date-r": "Traps: `sed -i` with an empty suffix passes on the Macs (its `date -r <epoch>` half)",
    "cut-c": "Traps: `cut -c` may count bytes on Linux",
    "git-floor": "Traps: A git feature newer than the oldest runner Mac's git",
    "maxsplit": "Traps: A positional `maxsplit` warns on Python 3.13+",
    "endless-pipe": "Traps: An endless producer in a pipe never ends on a CI runner",
    "patsub-amp": "Traps: An `&` in a `${x//pattern/replacement}` replacement",
    "pkill-f": "Traps: `pkill` with -f on a check's out folder name kills other sessions' checks",
    "conflict-marker": "Traps: A merge of main can commit its conflict markers",
    "py-floor": "no trap yet: a stdlib API newer than the Macs' Python 3.9 passes CI's 3.12+",
    "pep604": "no trap yet: `X | None` evaluated at def time is a TypeError on 3.9",
    "apostrophe-default": "Traps: An apostrophe inside `\"${x:-…}\"` runs the script's parse away",
    "patch-id-stable": "Traps: `git patch-id` with --stable is no \"same code\" test",
    "model-pin": "a Claude model is asked by its family's alias (`opus`, `sonnet`, `haiku`, `fable`), never by a version id: "
                 "a pin stays behind at the next generation (docs/model-aliases-2026-12-21.md)",
    "heredoc-loop": "Traps: A heredoc is a temp file under macOS's `/bin/sh`",
    "seconds-in-sh": "Traps: A test's stand-in may lean on the Mac's `/bin/sh` or coreutils",
    "sh-echo-escape": "Traps: A test's stand-in may lean on the Mac's `/bin/sh` or coreutils",
    "unset-pair": "Traps: A suite that tests attended behaviour must unset …",
    "alarm-timeouterror": "Traps: A test's SIGALRM handler must not raise `TimeoutError`",
    "registry-fails-open": "Traps: A fence that reads the registry through `scope_registry()` fails open",
}
ADVISORY = {"cut-c"}
KNOWN = set(METRICS) | set(RULES) | {"new-giant"}

WAIVER = re.compile(r"#\s*cq:\s*([a-z0-9-]+)\s*(.*)$")

# ---------------------------------------------------------------- reading files

CODE_EXT = {".py", ".sh", ".js", ".ts", ".mjs", ".cjs", ".tsx", ".zsh", ".bash"}


def is_test(rel: str) -> bool:
    return "tests" in rel.split("/")


def kind(rel: str, text: str | None) -> str:
    """py, sh, js (other code) or other: by suffix, else by the first line's interpreter."""
    first = text.split("\n", 1)[0] if text else ""
    if rel.endswith(".py") or (first.startswith("#!") and "python" in first):
        return "py"
    if rel.endswith((".sh", ".bash")) or (first.startswith("#!") and re.search(r"\b(bash|sh)\b", first)):
        return "sh"
    if os.path.splitext(rel)[1] in CODE_EXT:
        return "js"
    return "other"


def decode(data: bytes | None) -> str | None:
    """Text, or None for a binary (a NUL in its first 4 KiB) or a missing file."""
    if data is None or b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", "replace")


def git(root: str, *args: str, ok: tuple = (0,)) -> str:  # cq: git-wrapper the gate's own reads, its own error type
    r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, timeout=GIT_TIMEOUT)
    if r.returncode not in ok:
        raise GitError("git %s: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace").strip()))
    return r.stdout.decode("utf-8", "replace")


class GitError(Exception):
    pass


def blobs(root: str, ref: str, paths: list) -> dict:
    """{path: text or None} of each path at ref, read through one `git cat-file --batch`."""
    if not paths:
        return {}
    asked = [p for p in paths if "\n" not in p]   # cat-file's input is a line a path: one holding a newline is unread
    if not asked:
        return dict.fromkeys(paths)
    spec = "".join("%s:%s\n" % (ref, p) for p in asked).encode("utf-8")
    r = subprocess.run(["git", "-C", root, "cat-file", "--batch"], input=spec, capture_output=True, timeout=GIT_TIMEOUT)
    if r.returncode != 0:
        raise GitError("git cat-file --batch: %s" % r.stderr.decode("utf-8", "replace").strip())
    out, data, pos = dict.fromkeys(paths), r.stdout, 0
    for p in asked:
        nl = data.index(b"\n", pos)
        head = data[pos:nl].decode("utf-8", "replace").split()
        pos = nl + 1
        out[p] = None   # missing at ref, or a tree or commit (a path that became a directory, a submodule)
        # `<sha> <type> <size>`, then the object's bytes, whatever its type: skip them all. Anything else is
        # `<ref>:<path> missing`, whose path may hold spaces, with no bytes after it.
        if len(head) == 3 and head[1] in ("blob", "tree", "commit", "tag") and head[2].isdigit():
            size = int(head[2])
            if head[1] == "blob":
                out[p] = decode(data[pos:pos + size])
            pos += size + 1
    return out


def tracked(root: str, tops: tuple = ()) -> list:
    """Tracked paths (under tops when given), or a walk of the tree when root is no git checkout."""
    try:
        out = git(root, "ls-files", "-z", *tops)
        return sorted(p for p in out.split("\0") if p)
    except (GitError, OSError, subprocess.TimeoutExpired):
        res = []
        for top in tops or (".",):
            for d, dirs, names in os.walk(os.path.join(root, top)):
                dirs[:] = [x for x in dirs if x not in ("node_modules", "__pycache__", ".git")]
                for n in names:
                    res.append(os.path.relpath(os.path.join(d, n), root))
        return sorted(res)


def read_tree(root: str, rel: str) -> str | None:
    p = os.path.join(root, rel)
    if os.path.islink(p) or not os.path.isfile(p):
        return None
    try:
        with open(p, "rb") as fh:
            return decode(fh.read())
    except OSError:
        return None


# ---------------------------------------------------------------- waivers

def waivers(text: str | None) -> dict:
    """{line number: (name, reason)} of every `# cq:` marker in text."""
    out = {}
    for i, ln in enumerate((text or "").split("\n"), 1):
        m = WAIVER.search(ln)
        if m:
            out[i] = (m.group(1), m.group(2).strip())
    return out


def waiver_problem(name: str, reason: str) -> str:
    """'' for a good marker, else why it is not one."""
    if name not in KNOWN:
        return "names no metric or rule quality knows (%s)" % name
    if sum(1 for w in reason.split() if any(ch.isalnum() for ch in w)) < 3:   # a dash or a `#` is no word
        return "its reason is under three words"
    return ""


def marked(w: dict, names: tuple, lines: object) -> bool:
    """True when a marker naming one of names sits on one of lines."""
    return any(w.get(ln, ("",))[0] in names for ln in lines)


def marked_anywhere(w: dict, names: tuple) -> bool:
    return any(v[0] in names for v in w.values())


# ---------------------------------------------------------------- the ratchet's metrics

_PARSED: dict = {}
CACHE = False   # bin/quality's diff mode sets it: --whole parses each text once and would only hold memory


def parse(text: str) -> ast.AST:
    """ast.parse, once per text where CACHE is on: the ratchet and the lint read the same HEAD file (SyntaxError passes up)."""
    if not CACHE:
        return ast.parse(text)
    if text not in _PARSED:
        _PARSED[text] = ast.parse(text)
    return _PARSED[text]


def handler_is_broad(h: ast.ExceptHandler) -> bool:
    t = h.type
    if t is None:
        return True
    names = [t.id] if isinstance(t, ast.Name) else \
        [e.id for e in t.elts if isinstance(e, ast.Name)] if isinstance(t, ast.Tuple) else []
    return "Exception" in names or "BaseException" in names


def handler_is_silent(h: ast.ExceptHandler) -> bool:
    """The body does nothing: only pass, `...`, or continue."""
    return all(isinstance(s, (ast.Pass, ast.Continue)) or
               (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis)
               for s in h.body)


def fully_annotated(fn: ast.AST) -> bool:
    a = fn.args
    params = list(a.posonlyargs) + list(a.args) + list(a.kwonlyargs)
    if params and params[0].arg in ("self", "cls"):
        params = params[1:]
    params += [x for x in (a.vararg, a.kwarg) if x]
    return fn.returns is not None and all(p.annotation is not None for p in params)


SUBPROC = {"run", "check_output", "check_call", "call"}   # Popen has no timeout=: wait()'s or communicate()'s


def py_metrics(text: str, w: dict, c: dict) -> None:
    """Add one non-test Python file's counts to c; a file that does not parse counts nothing here."""
    try:
        tree = parse(text)
    except (SyntaxError, ValueError):
        return
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            at = (node.lineno,)
            if (node.end_lineno or node.lineno) - node.lineno + 1 > LONG_FN and not marked(w, ("long-function",), at):
                c["long-function"] += 1
            if not fully_annotated(node) and not marked(w, ("unannotated",), at):
                c["unannotated"] += 1
            if node.name == "git" and not marked(w, ("git-wrapper",), at):
                c["git-wrapper"] += 1
        elif isinstance(node, ast.ExceptHandler):
            at = (node.lineno,)
            silent, broad = handler_is_silent(node), handler_is_broad(node)
            if silent and not marked(w, ("silent-handler", "broad-silent", "broad-except") if broad else ("silent-handler",), at):
                c["silent-handler"] += 1
            # a broad-and-silent handler is one finding: either name's marker clears both counts
            if broad and not marked(w, ("broad-except", "broad-silent") if silent else ("broad-except",), at):
                c["broad-except"] += 1
            if broad and silent and not marked(w, ("broad-silent", "broad-except"), at):
                c["broad-silent"] += 1
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Attribute) and fn.attr in SUBPROC and isinstance(fn.value, ast.Name) \
                    and fn.value.id == "subprocess" and not any(k.arg in ("timeout", None) for k in node.keywords):
                if not marked(w, ("no-timeout",), range(node.lineno, (node.end_lineno or node.lineno) + 1)):
                    c["no-timeout"] += 1


def sh_functions(text: str) -> list:
    """(name, line) of each shell function definition."""
    out = []
    for i, ln in enumerate(text.split("\n"), 1):
        m = re.match(r"^\s*(?:function\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\)\s*(?:\{|$)", ln)
        if m:
            out.append((m.group(1), i))
    return out


def file_metrics(rel: str, text: str | None, as_kind: str | None = None) -> tuple:
    """(counts, waivers, line count) for one file at one end; occurrences on a marked line are left out. as_kind
    reads the text as that kind (the base side of a file HEAD's kind() calls Python: a #! line added, a rename to
    .py), so code that only became countable is no rise."""
    c = dict.fromkeys(METRICS, 0)
    if text is None:
        return c, {}, 0
    w = waivers(text)
    k, test = as_kind or kind(rel, text), is_test(rel)
    lines = text.split("\n")
    n = len(lines) - (1 if text.endswith("\n") else 0)
    if not test and k != "other" and n > GIANT and not marked_anywhere(w, ("giant",)):
        c["giant"] = n - GIANT
    if k != "other":
        for i, ln in enumerate(lines, 1):
            if ln.lstrip().startswith("#"):
                continue
            if LOAD_MODULE in ln and not marked(w, ("load-module",), (i,)):
                c["load-module"] += 1
            if not test and any(x in ln for x in PATH_LOAD) and not marked(w, ("path-load",), (i,)):
                c["path-load"] += 1
    if k == "py" and not test:
        py_metrics(text, w, c)
    if k == "sh":
        for name, ln in sh_functions(text):
            if test and rel != SUITE_LIB and name in HELPERS and not marked(w, ("pasted-helper",), (ln,)):
                c["pasted-helper"] += 1
            if not test and name == "git" and not marked(w, ("git-wrapper",), (ln,)):
                c["git-wrapper"] += 1
    return c, w, n


# ---------------------------------------------------------------- the trap lint

COMMENT_TAIL = re.compile(r"\s#\s.*$")


def code_part(line: str) -> str:
    """The line without a leading comment or a trailing ` # …`; '' for a comment line."""
    if line.lstrip().startswith("#"):
        return ""
    return COMMENT_TAIL.sub("", line)


SH_RULES = [
    ("sed-i", re.compile(r"\bsed\s+(?:-[a-zA-Z]+\s+)*-i(?:\s+(?:''|\"\")|\s+-e\b|\s+'s|\s+\"s|\s*$)")),
    # a `|| date -d` fallback on the line is the fix
    ("date-r", re.compile(r"^(?!.*\bdate\s+(?:-u\s+)?-d\b).*\bdate\s+(?:-u\s+)?-r\s")),
    ("cut-c", re.compile(r"\bcut\s+-c")),
    ("git-floor", re.compile(r"merge-tree\s+[^|;\n]*--write-tree|merge-tree[^|;\n]*--merge-base|--update-refs\b|"
                             r"patch-id\s+[^|;\n]*--verbatim|%\(ahead-behind:|\bgit\s+replay\b|"
                             r"merge-tree[^\n]*\s-X\s*(?:ours|theirs|find-renames)")),
    # a bounded reader of the redirect (`head -c N`, `head -n N` of urandom, `dd … count=`) is the trap's fix, not a
    # hit; the lookahead holds the leading whitespace, so an indented or `$( head` line is read as bounded too
    ("endless-pipe", re.compile(r"(?:^|[|;&(])(?!\s*(?:head\s+-c\s*\d|head\s+-n\s*\d+\s*<?\s*/dev/u?random\b|"
                                r"dd\b[^|;&()]*\bcount=))"
                                r"[^|;&()]*?(?:<\s*|\bcat\s+)/dev/(?:u?random|zero)\s*\||"
                                r"(?:^\s*|[;&]\s*|\$\(\s*)yes(?:\s+[^|;&]*)?\s*\|(?!\|)")),
    ("patsub-amp", re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*//?(?!/)[^}/]*/[^}\"']*(?<!\\)&[^}]*\}|"
                              r"\$\{[A-Za-z_][A-Za-z0-9_]*//[^}]*/[^}\"]*&")),
    ("pkill-f", re.compile(r"\bpkill\s+(?:-\w+\s+)*-f\b")),
    ("apostrophe-default", re.compile(r"\"\$\{[A-Za-z_][A-Za-z0-9_]*:-[^}$(]*'[^}]*\}")),
    ("patch-id-stable", re.compile(r"git\s+patch-id\s+--stable")),
    ("heredoc-loop", re.compile(r"^\s*done\s*<<[^<]")),
    # a version id asked for: a quoted id, or one after `--model`, a shell `NAME=` or a `:-` default. A price table's
    # key (`"id":`) and an index (`T["id"]`, `f(x)["id"]`) look a served id up and ask for nothing; a list's last
    # item is no index
    ("model-pin", re.compile(r"(?<![\w)\]]\[)[\"']claude-(?:opus|sonnet|haiku|fable)-\d[\w.\[\]-]*[\"'](?!\s*:)|"
                             r"(?:--model[ =]|(?:^|[\s;])\w+=|\bmodel=|:-)[\"']?claude-(?:opus|sonnet|haiku|fable)-\d")),
]
# a rule is tried on a file's lines only when one of its words is in the file (speed, not a rule)
NEEDLES = {"sed-i": ("sed",), "date-r": ("date",), "cut-c": ("cut",),
           "git-floor": ("merge-tree", "update-refs", "verbatim", "ahead-behind", "replay"),
           "endless-pipe": ("/dev/", "yes"), "patsub-amp": ("&",), "pkill-f": ("pkill",), "apostrophe-default": (":-",),
           "patch-id-stable": ("patch-id",), "heredoc-loop": ("done",),
           "model-pin": ("claude-opus-", "claude-sonnet-", "claude-haiku-", "claude-fable-")}
# live code alone: a bench pins its arms on purpose, and a test's fixtures record what once served
MODEL_PIN_PATHS = re.compile(r"modules/[^/]+/(?:bin|gate|lib|libexec|hooks)/")
PY_LINE_RULES = ("sed-i", "pkill-f", "patch-id-stable", "model-pin")   # shell inside Python strings: argv text, shell=True
GIT_IN_PY = re.compile(r"""["'](?:--write-tree|--update-refs|--verbatim)["']""")
# `--merge-base` is merge-tree's at 2.40 (git diff's is 2.30): read only beside a "merge-tree" argument
CONFLICT = re.compile(r"^(<<<<<<< |=======$|>>>>>>> )")
PY_HEREDOC = re.compile(r"python3?[^\n<]*<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
# any heredoc's opening (never a `<<<` here-string), for the marker on it that covers its body
HEREDOC_OPEN = re.compile(r"(?<!<)<<-?(?!<)\s*(['\"]?)\\?([A-Za-z_][A-Za-z0-9_]*)\1")
UNSET_PAIR = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED")

NEW_API = {  # name -> the first Python that has it; the Macs run 3.9
    ("module", "tomllib"): "3.11", ("attr", "datetime.UTC"): "3.11", ("from", "datetime.UTC"): "3.11",
    ("attr", "itertools.pairwise"): "3.10", ("from", "itertools.pairwise"): "3.10",
    ("attr", "itertools.batched"): "3.12", ("from", "itertools.batched"): "3.12",
    ("from", "typing.Self"): "3.11", ("from", "typing.TypeAlias"): "3.10", ("attr", "contextlib.chdir"): "3.11",
    ("attr", "enum.StrEnum"): "3.11", ("from", "enum.StrEnum"): "3.11", ("attr", "hashlib.file_digest"): "3.11",
    ("attr", "asyncio.TaskGroup"): "3.11", ("attr", "os.process_cpu_count"): "3.13",
}
# Only a body holding one of these is parsed: the AST rules cannot fire without one (speed, not a rule).
TRIGGER = re.compile(r"re\.(?:split|sub|subn)\(|strict=|slots=|kw_only=|tomllib|\bUTC\b|pairwise|batched|\bSelf\b|"
                     r"TypeAlias|chdir|StrEnum|file_digest|TaskGroup|process_cpu_count|--write-tree|--merge-base|"
                     r"--update-refs|--verbatim|isinstance\([^)\n]*\||(?::|->)\s*[\w\[\], .]+\||"
                     r"scope_registry|SIGALRM")
REGISTRY_ASKS = ("registry_unreadable", "read_registry")   # read_registry() returns the same verdict from one parse


def call_name(node: ast.Call) -> str:
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "") or ""


def py_rules(tree: ast.AST, lines: list, base: int, rel: str) -> list:
    """(rule, line, why) from one parsed Python body; base offsets a heredoc's lines into its file."""
    hits = []
    future = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and
                 any(a.name == "annotations" for a in n.names) for n in getattr(tree, "body", []))
    calls = set()
    alarm = is_test(rel) and any("SIGALRM" in x for x in lines)

    def add(rule: str, ln: int, why: str) -> None:
        hits.append((rule, base + ln, why))

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = call_name(node)
            calls.add(name)
            owner = getattr(getattr(node.func, "value", None), "id", None)
            if owner == "re" and name in ("split", "sub", "subn") and len(node.args) >= (3 if name == "split" else 4):
                add("maxsplit", node.lineno, "re.%s with %d positional arguments" % (name, len(node.args)))
            if name == "zip" and any(k.arg == "strict" for k in node.keywords):
                add("py-floor", node.lineno, "zip(strict=) is 3.10")
            if name == "dataclass" and any(k.arg in ("slots", "kw_only") for k in node.keywords):
                add("py-floor", node.lineno, "dataclass(slots/kw_only) is 3.10")
            if name == "isinstance" and len(node.args) == 2 and isinstance(node.args[1], ast.BinOp) \
                    and isinstance(node.args[1].op, ast.BitOr):
                add("pep604", node.lineno, "isinstance with X | Y is 3.10")
            consts = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            for v in consts:
                if GIT_IN_PY.search('"%s"' % v) or (v == "--merge-base" and "merge-tree" in consts):
                    add("git-floor", node.lineno, "a git flag newer than 2.37")
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            v = NEW_API.get(("attr", "%s.%s" % (node.value.id, node.attr)))
            if v:
                add("py-floor", node.lineno, "%s.%s is %s" % (node.value.id, node.attr, v))
        elif isinstance(node, ast.Import):
            for a in node.names:
                v = NEW_API.get(("module", a.name))
                if v:
                    add("py-floor", node.lineno, "%s is %s" % (a.name, v))
        elif isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                v = NEW_API.get(("from", "%s.%s" % (node.module, a.name)))
                if v:
                    add("py-floor", node.lineno, "%s.%s is %s" % (node.module, a.name, v))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not future:
            anns = [a.annotation for a in node.args.args + node.args.kwonlyargs + node.args.posonlyargs if a.annotation]
            anns += [node.returns] if node.returns else []
            if any(isinstance(x, ast.BinOp) and isinstance(x.op, ast.BitOr) for an in anns for x in ast.walk(an)):
                add("pep604", node.lineno, "an X | Y annotation without `from __future__ import annotations`")
        elif isinstance(node, ast.Raise) and node.exc is not None and alarm:
            # a test's alarm handler; a tool's may raise TimeoutError where its caller catches it on purpose
            e = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            if isinstance(e, ast.Name) and e.id == "TimeoutError":
                add("alarm-timeouterror", node.lineno, "a SIGALRM handler raising TimeoutError: raise a BaseException subclass")
    if "scope_registry" in calls and not calls & set(REGISTRY_ASKS) and not rel.endswith("hooks/common.py"):
        add("registry-fails-open", 1, "scope_registry() called with no registry_unreadable() or read_registry() beside it")
    return hits


def parse_if_needed(body: str) -> ast.AST | None:
    if not TRIGGER.search(body):
        return None
    try:
        return parse(body)
    except (SyntaxError, ValueError):
        return None   # an unquoted heredoc with $vars is not Python until the shell expands it


def quoted(line: str, pos: int) -> bool:
    """True when line[pos] sits inside a '…' or "…" string; a `$(` inside double quotes opens a fresh context."""
    stack, i = [], 0
    while i < pos and i < len(line):
        c, top = line[i], (stack[-1] if stack else "")
        if top == "'":
            if c == "'":
                stack.pop()
        elif top == "$'":   # ANSI-C quoting: a backslash escapes, `\'` included
            if c == "\\":
                i += 1
            elif c == "'":
                stack.pop()
        elif c == "\\":
            i += 1
        elif top in ("", "(") and line.startswith("$'", i):
            stack.append("$'")
            i += 1
        elif top == '"' and c == '"':
            stack.pop()
        elif line.startswith("$(", i):
            stack.append("(")
            i += 1
        elif top in ("", "(") and c in "'\"":
            stack.append(c)
        elif top == "(" and c == ")":
            stack.pop()
        i += 1
    return bool(stack) and stack[-1] in ("'", '"', "$'")


def heredoc_bodies(lines: list, pattern: re.Pattern) -> list:
    """(the opening line's number, [body lines]) of each heredoc whose opening line matches pattern and whose
    terminator line is found; a `<<word` with none opens nothing, and the scan goes on from the next line."""
    out, n = [], 0
    while n < len(lines):
        # the first match whose `<<` is shell, never text inside a quoted string (`printf "… <<EOF …"`)
        m = next((x for x in pattern.finditer(lines[n]) if not quoted(lines[n], x.start() + x.group(0).index("<<"))), None)
        if m and not lines[n].lstrip().startswith("#"):
            tag = m.group(m.lastindex)
            k = n + 1
            while k < len(lines) and lines[k].strip() != tag:
                k += 1
            if k < len(lines):
                out.append((n + 1, lines[n + 1:k]))
                n = k
            # no terminator: a `<<word` in text or a mis-pairing opens nothing, and the lines after it stay read
        n += 1
    return out


def line_rules(rel: str, text: str, lines: list, names: tuple) -> list:
    """(rule, line, '') of each line-pattern rule in names that matches a line's code part."""
    active = [(r, rx) for r, rx in SH_RULES if r in names and any(n in text for n in NEEDLES[r])]
    hits = []
    if not active:
        return hits
    if not MODEL_PIN_PATHS.match(rel):
        active = [(r, rx) for r, rx in active if r != "model-pin"]
    for i, ln in enumerate(lines, 1):
        c = code_part(ln)
        if c:
            hits += [(r, i, "") for r, rx in active if rx.search(c)]
    return hits


def paren_depth(line: str, pos: int) -> int:
    """How many `(` (a subshell's or a `$(`'s) are open, outside quotes, before line[pos]."""
    depth = 0
    for i in range(min(pos, len(line))):
        if line[i] in "()" and not quoted(line, i):
            depth += 1 if line[i] == "(" else -1
    return max(depth, 0)


def unsets(text: str, var: str) -> bool:
    """A suite clears var: an `unset` naming it (a command of its own after `;`, `&&`, `||`, `{`, `then`, `do` or
    `else` too, never inside a `(…)` or `$(…)`, whose subshell clears it for itself alone, nor inside a quoted
    string), an `env -u` naming it, or a reset loop over its prefix (`env | sed … CLAUDE[…`, `CLAUDE_[…`, a group
    `(DISPATCH|CLAUDE)_[…` in any position, or BRE's escaped group)."""
    at = re.compile(r"(?:^|[;&|{]|\b(?:then|do|else)\s)\s*unset\b[^\n#;&|]*\b%s\b" % var)
    for line in text.split("\n"):
        if any(not quoted(line, m.start()) and paren_depth(line, m.start()) == 0 for m in at.finditer(line)):
            return True
    if re.search(r"\benv\b[^\n#;&|]*\s-u\s*%s\b" % var, text):
        return True
    # the prefix as a group's first or middle member (`CLAUDE|`, BRE `CLAUDE\|`), its last (`CLAUDE)_[`), or alone
    return bool(re.search(r"env \| sed[^\n]*\b(%s(?:_?[\[|]|\\?\)_?\[|\\\|)|%s\b)" % (var.split("_")[0], var), text))


def sh_file_rules(rel: str, text: str, lines: list) -> list:
    hits = line_rules(rel, text, lines, [r for r, _ in SH_RULES])
    for start, body in heredoc_bodies(lines, PY_HEREDOC):
        tree = parse_if_needed(textwrap.dedent("\n".join(body)))   # a workflow's `run: |` indents its heredoc
        if tree is not None:
            hits += py_rules(tree, body, start, rel)
    # HEREDOC_OPEN, not a tag at the line's end: `cat <<'EOF' > "$stub"` writes a stub as surely as `cat > … <<'EOF'`
    stubs = [(s, b) for s, b in heredoc_bodies(lines, HEREDOC_OPEN) if b and b[0].strip().startswith("#!/bin/sh")]
    if lines and lines[0].startswith("#!/bin/sh"):
        stubs.append((0, lines))
    for start, body in stubs:
        for j, ln in enumerate(body, 1):
            c = code_part(ln)
            if re.search(r"\$SECONDS\b", c):
                hits.append(("seconds-in-sh", start + j, "`$SECONDS` is bash: under dash the loop never runs"))
            if re.search(r"\becho\b[^\n]*\\x[0-9a-fA-F]", c):
                hits.append(("sh-echo-escape", start + j, "dash's echo prints a backslash-x raw: printf '%s\\n'"))
    if is_test(rel):
        has = [unsets(text, v) for v in UNSET_PAIR]
        if has[0] != has[1]:
            hits.append(("unset-pair", 1, "a suite that unsets one of %s and %s must unset the other" % UNSET_PAIR))
    return hits


ARITH = re.compile(r"\$\(\((?:[^()]|\([^()]*\))*\)\)")


def heredoc_openers(lines: list) -> dict:
    """{body line: its heredoc's opening line}: a fixture's data cannot hold a marker, so its opener may."""
    out = {}
    # a `$'…'` string or an arithmetic `$((…))` holds a `<<` that opens no heredoc
    plain = [("" if "$'" in ln else ARITH.sub("", ln)) for ln in lines]
    for start, body in heredoc_bodies(plain, HEREDOC_OPEN):
        for j in range(1, len(body) + 1):
            out[start + j] = start
    return out


def docstring_lines(tree: ast.AST) -> set:
    """The line numbers of every docstring in a parsed module: prose, which a shell rule never reads."""
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                out.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return out


def conflict_hits(lines, markdown=False) -> list:
    """Each conflict marker's line. `<<<<<<< ` and `>>>>>>> ` always count, and so does a bare `=======` (AGENTS.md's
    grep: a hand resolution can drop one side's marker and keep it), except in Markdown outside an open `<<<<<<< `
    block, where it is a setext heading's underline (the S1–S3 landing review)."""
    hits, open_ = [], False
    for i, ln in enumerate(lines, 1):
        m = CONFLICT.match(ln)
        if not m:
            continue
        if ln.startswith("<<<<<<< "):
            open_ = True
        elif ln.startswith(">>>>>>> "):
            open_ = False
        elif markdown and not open_:
            continue
        hits.append(("conflict-marker", i, ""))
    return hits


MODEL_ROW = re.compile(r'"model"\s*:\s*"claude-(?:opus|sonnet|haiku|fable)-\d')
SETTINGS_JSON = re.compile(r"modules/[^/]+/settings/[^/]+\.json$")


def lint_text(rel: str, text: str | None) -> list:
    """(rule, line, text) of every unwaived hit in one file; cut-c's included (the caller says advisory)."""
    if text is None:
        return []
    lines = text.split("\n")
    hits = conflict_hits(lines, markdown=rel.endswith((".md", ".markdown")))
    k = kind(rel, text)
    under = rel.startswith(("modules/", ".github/"))
    if SETTINGS_JSON.match(rel):   # a row's model (JSON holds no marker, so no waiver: a pin there is always moved)
        hits += [("model-pin", i, "") for i, ln in enumerate(lines, 1) if MODEL_ROW.search(ln)]
    if under and (k == "sh" or rel.endswith((".yml", ".yaml"))):
        hits += sh_file_rules(rel, text, lines)
    elif under and k == "py":
        tree = parse_if_needed(text)
        if tree is not None:
            hits += py_rules(tree, lines, 0, rel)
        line_hits = line_rules(rel, text, lines, PY_LINE_RULES)
        if line_hits:
            try:
                prose = docstring_lines(tree if tree is not None else parse(text))
            except (SyntaxError, ValueError):
                prose = set()
            hits += [h for h in line_hits if h[1] not in prose]
    w = waivers(text)
    opener = heredoc_openers(lines) if k == "sh" or rel.endswith((".yml", ".yaml")) else {}
    out, seen = [], set()
    for rule, ln, why in hits:
        if (rule, ln) in seen:
            continue
        seen.add((rule, ln))
        if (marked_anywhere(w, (rule,)) if rule in WHOLE_FILE else marked(w, (rule,), (ln, opener.get(ln)))):
            continue
        shown = lines[ln - 1].strip()[:140] if 0 < ln <= len(lines) and rule not in WHOLE_FILE else ""
        out.append((rule, ln, (shown + ("   [%s]" % why if why and shown else why)).strip()))
    return out


# ---------------------------------------------------------------- bash -n under /bin/bash

BASH = "/bin/bash"


def bash_version() -> str:
    try:
        r = subprocess.run([BASH, "-c", "echo $BASH_VERSION"], capture_output=True, timeout=10)
        return r.stdout.decode("utf-8", "replace").strip() or "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return ""


def is_bash(rel: str, text: str | None) -> bool:
    """A file /bin/bash should parse: a shell file by suffix or by its first line (sh stubs included)."""
    return text is not None and kind(rel, text) == "sh"


def bash_n(text: str) -> str:
    """'' when /bin/bash parses text, else its first error line."""
    r = subprocess.run([BASH, "-n"], input=text.encode("utf-8"), capture_output=True, timeout=30)
    if r.returncode == 0:
        return ""
    err = r.stderr.decode("utf-8", "replace").strip().splitlines()
    return err[0] if err else "exit %d" % r.returncode


# ---------------------------------------------------------------- ruff and shellcheck (code-quality S3)
# Two pinned binaries, run, never imported (D1-A, D4-A): settings/tools.json holds each one's version and, per
# platform, its release asset's URL and sha256. A binary is found in the tool dir first (QUALITY_TOOLS, else the
# regatta config dir's tools/<name>-<version>/<name>, where wharf's sync.py fetches it at a session start), then
# on PATH (CI's linux-tools.sh puts its fetch there). Where neither has it, the gate fails where linux-tools.sh ran
# (LINUX_TOOLS=1) and prints SKIP anywhere else. QUALITY_OS and QUALITY_MACHINE name the platform instead of this
# host's (the suite's way to fetch for another).

TOOLS_JSON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "settings", "tools.json")
RUFF_SELECT = "F821,F811,F841,F504,B006,B008,B034,E722,PLE"
RUFF_TARGET = "py39"
RUFF_CODE = re.compile(r"^(F821|F811|F841|F504|B006|B008|B034|E722|PLE\d*)$")
RUFF_LINE = re.compile(r"^(.+?):(\d+):(\d+): (.+)$")
SC_CODES = (2319,)    # beside every error: `$?` read after a condition changed it
TOOL_TIMEOUT = 600    # one run of either binary: a 6,000-line suite takes shellcheck about 50 s on a loaded box
# Serial runs alone cannot contain extended analysis (the brief records an 8.3 GB peak on a large suite).
# Bound its input, not the runner labels: the known killed files are 450-700 KB. Below this limit a SIGKILL
# still retries without extended analysis. This is a workload bound, not an RSS guarantee.
SC_EXTENDED_MAX_BYTES = 256 * 1024
SC_OOM_ADJ_PATH = "/proc/self/oom_score_adj"
SC_OOM_SCORE_ADJ = "1000"
# One shellcheck at a time; the wait is not counted in TOOL_TIMEOUT, and a retry keeps its slot.
SHELLCHECK_SLOTS = threading.BoundedSemaphore(1)
FETCH_TIMEOUT = 180
# a code is letters then digits (F821, PLE1307), or PLE alone: a reason's leading capital word (OK, CI) is no code
NOQA = re.compile(r"#\s*noqa:\s*((?:(?:[A-Z]{1,4}[0-9]{1,4}|PLE)\b[\s,]*)+)(.*)$")


class ToolError(Exception):
    """A binary that ran and answered nothing the gate can read: the change cannot be judged (exit 2)."""


def load_tools(env: dict) -> dict:
    with open(env.get("QUALITY_TOOLS_JSON") or TOOLS_JSON, encoding="utf-8") as fh:
        return json.load(fh)["tools"]


def os_name(env: dict) -> str:
    return (env.get("QUALITY_OS") or platform.system()).lower()


def platform_key(env: dict) -> str:
    """darwin-arm64, linux-x86_64 …: tools.json's asset keys (the kernel's aarch64 and amd64 read as arm64, x86_64)."""
    m = (env.get("QUALITY_MACHINE") or platform.machine()).lower()
    return "%s-%s" % (os_name(env), {"aarch64": "arm64", "amd64": "x86_64"}.get(m, m))


def _home_path(path: str, env: dict) -> str:
    """A leading `~` against this env's HOME, as the core's readers expand REGATTA_CONFIG (a settings.json or
    launchd env passes it unexpanded, and a relative `~/…` would land in the caller's cwd)."""
    if path == "~" or path.startswith("~/"):
        return (env.get("HOME") or os.path.expanduser("~")) + path[1:]
    return os.path.expanduser(path)


def tool_dir(env: dict) -> str:
    if env.get("QUALITY_TOOLS"):
        return _home_path(env["QUALITY_TOOLS"], env)
    cfg = env.get("REGATTA_CONFIG") or os.path.join(env.get("HOME") or os.path.expanduser("~"), ".config", "regatta")
    return os.path.join(_home_path(cfg, env), "tools")


def pinned_path(dest: str, name: str, version: str) -> str:
    return os.path.join(dest, "%s-%s" % (name, version), name)


def find_tool(name: str, env: dict, tools: dict) -> tuple:
    """(path, how it was found) of a binary, or (None, where it was looked for)."""
    p = pinned_path(tool_dir(env), name, tools[name]["version"])
    if os.path.isfile(p) and os.access(p, os.X_OK):
        return p, "%s %s from %s" % (name, tools[name]["version"], tool_dir(env))
    w = shutil.which(name, path=env.get("PATH") or os.defpath)
    if w:
        return w, "%s from PATH (%s)" % (name, w)
    return None, "no %s in %s or on PATH" % (name, tool_dir(env))


def fetched(binary: str) -> bool:
    """A whole earlier fetch: its marker and its binary both there."""
    return os.path.isfile(os.path.join(os.path.dirname(binary), ".complete")) and os.path.isfile(binary)


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_tool(name: str, dest: str, env: dict, tools: dict) -> str:
    """The pinned binary of `name` for this platform at dest/<name>-<version>/<name>: kept when a whole earlier
    fetch is there, else downloaded with curl, checked against tools.json's sum and unpacked (only the member
    named after the tool). Raises ValueError for a sum that differs, a platform with no asset or an archive
    without the member, OSError or TimeoutExpired for a download that failed; nothing is left half-written."""
    t = tools[name]
    asset = t["assets"].get(platform_key(env))
    if not asset:
        raise ValueError("%s %s: tools.json has no asset for %s" % (name, t["version"], platform_key(env)))
    binary = pinned_path(dest, name, t["version"])
    home = os.path.dirname(binary)
    if fetched(binary):
        return binary
    os.makedirs(dest, exist_ok=True)
    work = tempfile.mkdtemp(prefix=".fetch-%s-" % name, dir=dest)
    try:
        archive = os.path.join(work, "archive")
        r = subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", str(FETCH_TIMEOUT), "-o", archive, asset["url"]],
                           capture_output=True, timeout=FETCH_TIMEOUT + 60)
        if r.returncode != 0:
            raise OSError("curl %s: exit %d %s" % (asset["url"], r.returncode, r.stderr.decode("utf-8", "replace").strip()))
        got = sha256_of(archive)
        if got != asset["sha256"]:
            raise ValueError("%s: its sha256 is %s, tools.json pins %s" % (asset["url"], got, asset["sha256"]))
        stage = os.path.join(work, "stage")
        os.makedirs(stage)
        try:
            with tarfile.open(archive) as tf:
                members = [m for m in tf.getmembers() if m.isfile() and os.path.basename(m.name) == name]
                if len(members) != 1:
                    raise ValueError("%s: %d members named %s in the archive" % (asset["url"], len(members), name))
                src = tf.extractfile(members[0])
                with open(os.path.join(stage, name), "wb") as out:
                    shutil.copyfileobj(src, out)
        except tarfile.TarError as e:
            raise ValueError("%s: not a readable archive (%s)" % (asset["url"], e))
        os.chmod(os.path.join(stage, name), 0o755)
        open(os.path.join(stage, ".complete"), "w").close()
        if os.path.isdir(home) and not fetched(binary):
            shutil.rmtree(home)   # an earlier fetch that died before its marker, or a binary lost since
        try:
            os.rename(stage, home)
        except OSError:
            if not fetched(binary):   # another fetch finished first: its copy stands
                raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return binary


def ruff_hits(binary: str, texts: dict) -> list:
    """[(rel, line, 'CODE message')]: ruff's select over {rel: text}, run on a scratch copy of exactly those texts
    (HEAD's blobs in a diff, the tree in --whole), with no config file read (--isolated)."""
    rels = sorted(r for r, t in texts.items() if t is not None)
    if not rels:
        return []
    with tempfile.TemporaryDirectory(prefix="quality-ruff-") as d:
        for rel in rels:
            p = os.path.join(d, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(texts[rel])
        r = subprocess.run([binary, "check", "--no-cache", "--isolated", "--ignore-noqa", "--select", RUFF_SELECT,
                            "--target-version", RUFF_TARGET, "--output-format", "concise", "--"] + rels,
                           cwd=d, capture_output=True, timeout=TOOL_TIMEOUT)
    out = r.stdout.decode("utf-8", "replace")
    hits = [(m.group(1), int(m.group(2)), m.group(4)) for m in map(RUFF_LINE.match, out.splitlines()) if m]
    if r.returncode not in (0, 1) or (r.returncode == 1 and not hits):
        raise ToolError("ruff exited %d: %s" % (r.returncode, (r.stderr.decode("utf-8", "replace") or out).strip()[:300]))
    # --ignore-noqa: a bare `# noqa`, `# NOQA`, `# ruff: noqa` or `# flake8: noqa` would hide a hit with no WAIVER
    # line; here a hit is cleared only by a `# noqa:` on its line that names its code, which the gate reads
    named = {rel: {ln: what[len("noqa: "):].split(",") for ln, what, _ in tool_markers(rel, texts[rel])} for rel in rels}
    return [h for h in hits if not noqa_clears(named.get(h[0], {}).get(h[1], []), h[2].split(" ", 1)[0])]


def noqa_clears(codes: list, code: str) -> bool:
    return any(code == c or (c.isalpha() and code.startswith(c)) for c in codes)


def _shellcheck_cmd(cmd: list) -> list:
    """On Linux, raise only the shellcheck child's oom_score_adj to 1000 before exec so a runner's OOM kill
    picks shellcheck rather than its caller and the SIGKILL fallback runs. Uses /bin/sh + exec (posix_spawn)
    instead of preexec_fn because quality invokes shellcheck_hits from a ThreadPoolExecutor; write failures
    are ignored and non-Linux platforms are unchanged."""
    if sys.platform.startswith("linux") and os.path.exists("/bin/sh"):
        return [
            "/bin/sh", "-c",
            'p=$1; shift; { printf "%s\\n" "$1" > "$p"; } 2>/dev/null || true; shift; exec "$@"',
            "quality-shellcheck",
            SC_OOM_ADJ_PATH,
            SC_OOM_SCORE_ADJ,
        ] + cmd
    return cmd


def shellcheck_hits(binary: str, rel: str, text: str, extended: bool = True) -> tuple[list, bool]:
    """(hits, extended analysis used), hits being (line, 'SCnnnn level: message', the line's text).

    Large inputs and a killed extended pass use basic analysis, visibly: SC2319 needs extended analysis.
    A file without a shebang is read as bash; one with it, as its shebang says. A failed basic pass still raises.
    """
    with tempfile.TemporaryDirectory(prefix="quality-sc-") as d:
        p = os.path.join(d, os.path.basename(rel) or "file")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        size = len(text.encode("utf-8"))
        if extended and size > SC_EXTENDED_MAX_BYTES:
            shellcheck_fallback(rel, "%d bytes exceeds the %d-byte extended-analysis limit" % (size, SC_EXTENDED_MAX_BYTES))
            extended = False
        # Set both modes explicitly: neither a directive in the file nor a login may choose the gate's mode.
        args = [binary, "-f", "json1", "-S", "warning", "--norc"]
        tail = [] if text.startswith("#!") else ["--shell=bash"]
        env = {k: v for k, v in os.environ.items() if k != "SHELLCHECK_OPTS"}   # the verdict is the gate's, not a login's
        with SHELLCHECK_SLOTS:
            r = subprocess.run(
                _shellcheck_cmd(args + ["--extended-analysis=%s" % str(extended).lower()] + tail + [p]),
                stdin=subprocess.DEVNULL, capture_output=True, timeout=TOOL_TIMEOUT, env=env)
            if extended and r.returncode == -signal.SIGKILL:
                shellcheck_fallback(rel, "extended analysis was killed by SIGKILL")
                extended = False
                r = subprocess.run(
                    _shellcheck_cmd(args + ["--extended-analysis=false"] + tail + [p]),
                    stdin=subprocess.DEVNULL, capture_output=True, timeout=TOOL_TIMEOUT, env=env)
    try:
        comments = json.loads(r.stdout.decode("utf-8", "replace"))["comments"]
        if r.returncode not in (0, 1) or not isinstance(comments, list) or (r.returncode == 1 and not comments):
            raise ValueError("unsuccessful shellcheck run")
    except (ValueError, KeyError, TypeError):
        raise ToolError("shellcheck on %s exited %d: %s" % (rel, r.returncode, r.stderr.decode("utf-8", "replace").strip()[:300]))
    lines = text.split("\n")
    return [(c["line"], "SC%d %s: %s" % (c["code"], c["level"], c["message"]),
             lines[c["line"] - 1].strip() if 0 < c["line"] <= len(lines) else "")
            for c in comments if c.get("level") == "error" or c.get("code") in SC_CODES], extended


def shellcheck_fallback(rel: str, reason: str) -> None:
    # Print at the fallback, even if another file or the retry later raises: buffered Report lines would be lost.
    print("WAIVER shellcheck %s: %s; checking with --extended-analysis=false (SC2319 unavailable)" % (rel, reason),
          flush=True)


def noqa_split(raw: str) -> tuple:
    """(codes, the words given back to the reason) of a noqa's code list: the codes run to the last one in ruff's
    select or joined to the one before by a comma, as ruff reads them all; code-shaped words after it start the reason
    (`# noqa: B008 S1 binds it`: a step name, not a code), while `# noqa: F841 S1 B008 …` still names B008."""
    parts = re.findall(r"([A-Z]{1,4}[0-9]{1,4}|PLE)\b([\s,]*)", raw)
    last = 0
    for n, (code, _) in enumerate(parts):
        if n == 0 or RUFF_CODE.match(code) or "," in parts[n - 1][1]:
            last = n
    return [c for c, _ in parts[:last + 1]], "".join(c + a for c, a in parts[last + 1:])


def tool_markers(rel: str, text: str | None, as_kind: str | None = None) -> list:
    """[(line, 'noqa: …' or 'shellcheck disable=…', its reason)]: a Python line's noqa naming a code ruff's select
    holds, and a shell file's shellcheck directive; quality prints each new one as a WAIVER line."""
    k = as_kind or kind(rel, text)
    if k == "sh":
        return [x for x in (sh_directive(i, ln) for i, ln in enumerate((text or "").split("\n"), 1)) if x]
    if k != "py":
        return []
    comments = py_comments(text or "")
    res = []
    for i, line in enumerate((text or "").split("\n"), 1):
        # a string's `# noqa` is text: a comment begins at or before the match, by Python's own tokenizer
        m = next((x for x in NOQA.finditer(line) if comment_at(comments, i, line, x.start())), None)
        if not m:
            continue
        codes, given = noqa_split(m.group(1))
        if not any(RUFF_CODE.match(c) for c in codes):
            continue
        res.append((i, "noqa: " + ",".join(codes), (given + m.group(2)).strip().lstrip("#—–-:").strip()))
    return res


SC_DIRECTIVE = re.compile(r"(?i)#\s*shellcheck\s+")
SC_COMMENT = re.compile(r"\s#")   # shellcheck reads a directive's keys up to the next comment
SC_KEY = re.compile(r"""(?i)(?:^|\s)([a-z][a-z-]*)=("[^"]*"|'[^']*'|[^\s#"']*)""")
SC_DISABLE_ANY = re.compile(r"(?i)disable=")
SC_ALL = re.compile(r"""(?i)disable=["']?[^\s#]*?(?<![a-z])all(?![a-z0-9])""")   # within the value, never the reason


def sh_directive(i: int, line: str) -> tuple | None:
    """(line, 'shellcheck disable=…', its reason) of a shellcheck directive with disable= keys: every key, quoted
    or not, as shellcheck reads them (`disable="all"`, `disable=SC2034 disable=all`); the reason is what is left."""
    m = next((x for x in SC_DIRECTIVE.finditer(line) if not quoted(line, x.start())), None)
    if not m:
        return None
    rest = line[m.end():]
    cut = next((x.start() for x in SC_COMMENT.finditer(rest) if not quoted(rest, x.start() + 1)), len(rest))
    keys, after = rest[:cut], rest[cut:].strip().lstrip("#").strip()
    codes, seen = [], 0
    for key, value in SC_KEY.findall(keys):
        if key.lower() == "disable":   # a quoted value is read to its first space, as shellcheck reads it
            seen += 1
            word = (value.strip("\"'").split() or [""])[0]
            codes += [c for c in word.split(",") if c]
    # shellcheck reads keys back to back with no space between (Parser.hs' readKey ends in `many linewhitespace`), so
    # `disable=SC2034disable=all` disables everything; a `disable=` SC_KEY did not read, or an `all` anywhere in the
    # keys, reads as `all`, which fails (fail closed: the S1-S3 landing review)
    if (len(SC_DISABLE_ANY.findall(keys)) > seen or SC_ALL.search(keys)) and "all" not in codes:
        codes.append("all")
    if not codes:
        return None
    reason = after or SC_KEY.sub(" ", keys).strip().lstrip("—–-:").strip()
    return i, "shellcheck disable=" + ",".join(codes), reason


def py_comments(text: str) -> dict | None:
    """{line: the column its comment starts at}, by Python's tokenizer; None when the text does not tokenize."""
    out = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):   # lines by "\n" alone, as tool_markers counts
            if tok.type == tokenize.COMMENT:
                out[tok.start[0]] = tok.start[1]
    except (tokenize.TokenError, SyntaxError, ValueError):
        return None
    return out


def comment_at(comments: dict | None, i: int, line: str, pos: int) -> bool:
    if comments is None:   # untokenizable text: the shell-style scanner's best guess
        return not quoted(line, pos)
    return i in comments and comments[i] <= pos


# ---------------------------------------------------------------- the trap-bullet rule

TRAP_MECHANISM = re.compile(r"(?:^|[\s(`])(rule|prose):\s*\S")
# the path-scoped rule files the Traps live in (traps-scoped, 2026-12-08): each loads with the paths it names
TRAP_FILE = re.compile(r"^\.claude/rules/traps-[^/]+\.md$")
# AGENTS.md's Traps section once it is the index: a bullet added there goes in one of the files instead
TRAP_INDEX = ".claude/rules/traps-"
RULES_DIR = ".claude/rules/"


def is_trap_file(rel: str) -> bool:
    return bool(TRAP_FILE.match(rel))


def is_stray_rule(rel: str) -> bool:
    """A `.md` under `.claude/rules/` that is no top-level trap file. Edge-case choice (2026-12-09): such a file is
    refused when added, not read as one more trap file. Two readers hold the same top-level `traps-*.md` pattern
    (this module's, plumb's usage-report for the recurrence count), AGENTS.md's index names files by it, and
    check_scope.py skips every suite for any `.claude/rules/**.md`; widening the pattern would mean a second copy to
    keep in step and a form (paths, an index row) for every rules file, while a bullet in a file nothing counts or
    indexes would otherwise escape the `rule:`/`prose:` rule unseen. It applies only in a repo that keeps its traps
    in files (quality's `keeps_trap_files`), and a move counts as new (the change is read with `--no-renames`).
    Refusing only a file holding a trap-shaped
    bullet was tried and dropped (the fix round's review): the rule counts any `- ` line as a trap, and a file let
    in once is never judged again when a later branch adds traps to it. A rules file of other guidance is a
    decision for its own change, which widens this."""
    return rel.startswith(RULES_DIR) and rel.endswith(".md") and not is_trap_file(rel)


# a line a frontmatter may hold: a `key:`, a `#` comment, an indented line or a list item that is no bold-led
# bullet; a blank line ends the run (a frontmatter here holds none), so a plain bullet after one is never hidden
FM_LINE = re.compile(r"^(?:\s*#.*|[A-Za-z_][\w-]*\s*:.*|\s+\S.*|-\s+(?!\*\*)\S.*)$")

def _yaml_value(v: str) -> str:
    """V without a trailing ` # comment` (a whole-comment value reads as empty)."""
    v = v.strip()
    if v.startswith("#"):
        return ""
    head = ""
    if v[:1] in ("'", '"') and v.find(v[0], 1) > 0:  # a quoted value keeps a ` #` inside its quotes
        end = v.find(v[0], 1) + 1
        head, v = v[:end], v[end:]
    return (head + re.sub(r"\s+#.*$", "", v)).strip()


NO_PATHS = "the frontmatter names no non-empty `paths:` entry, so the file would load into every session"


def _paths_problem(body: list) -> str | None:
    """None when frontmatter lines BODY give `paths:` at least one non-empty entry, inline (`paths: x`, a flow list
    `[x, y]`) or as `- x` items below it; else why not. `paths: []`, `""`, `null` or `~`, and items that are all
    empty, and so do blank quoted values. A second `paths` key fails (parsers differ: some keep the last, some refuse
    the whole frontmatter), and so does a value led by a YAML indicator (a block scalar `|`/`>`, an anchor, an alias,
    a tag, a mapping `{`, a complex key `?`), which this reader does not resolve, a quote or a flow list that does not
    close on its line, and a `- ` item on the key's own line. Every refusal is loud; none passes a shape it cannot
    read."""
    # a key needs a space or the line's end after its colon: `paths:"x"` is one plain string to YAML, no key
    keys = [(j, m) for j, m in ((j, re.match(r"^paths\s*:(?=\s|$)", x)) for j, x in enumerate(body)) if m]
    if len(keys) > 1:
        return "the frontmatter names `paths:` more than once, which a YAML parser may refuse: keep one"
    for j, m in keys:
        v = _yaml_value(body[j][m.end():])
        if re.match(r"-(\s|$)", v):
            return "`paths:` holds a list item on its own line: put each `- \"<glob>\"` on a line below the key"
        if v.startswith("["):
            if not v.endswith("]"):
                return "`paths:` is a flow list that does not close on its line, which this reader does not read: " \
                       "write it as a `- \"<glob>\"` list"
            items = [_scalar(i) for i in v[1:-1].split(",")]
            bad = next((p for _, p in items if p), None)
            return bad or (None if any(t for t, _ in items) else NO_PATHS)
        if v:
            t, bad = _scalar(v)
            return bad or (None if t else NO_PATHS)
        for y in body[j + 1:]:
            if y.lstrip().startswith("#"):
                continue
            item = re.match(r"^\s*-\s*(.*)$", y)
            if not item:
                break
            t, bad = _scalar(item.group(1))
            if bad:
                return bad
            if t:
                return None
    return NO_PATHS


# a value led by a YAML indicator this reader does not resolve: a block scalar, an anchor, an alias, a tag, a
# mapping, a complex key or a reserved character
_INDICATOR = re.compile(r"[|>&*!%@`{},\]]|\?(\s|$)")
_NULLS = {"null", "Null", "NULL", "~"}
# a YAML 1.2 core value that is no string: a boolean or a number names no glob
_NOT_STRING = re.compile(r"(?i:true|false|[-+]?\.inf|\.nan)$"
                         r"|[-+]?(\.\d+|\d+(\.\d*)?)([eE][-+]?\d+)?$|0x[0-9a-fA-F]+$|0o[0-7]+$")


def _scalar(v: str) -> tuple:
    """(text, problem) of one YAML scalar V, its comment cut, its quotes taken off and a null read as empty: the text
    names a path when it holds more than blanks. A quote that never closes, or a value led by an indicator, is a
    problem: none passes a shape this reader cannot read."""
    v = _yaml_value(v)
    if v[:1] in ("'", '"'):
        if len(v) < 2 or v[-1] != v[0]:
            return "", "`paths:` holds a quote that does not close on its line: write each glob as `- \"<glob>\"`"
        return v[1:-1].strip(), None
    if _INDICATOR.match(v):
        return "", "`paths:` holds a YAML indicator (a block scalar, an anchor, an alias, a tag or a mapping) " \
                   "this reader does not resolve: write it as a `- \"<glob>\"` list"
    if _NOT_STRING.match(v):
        return "", f"`paths:` holds `{v}`, a boolean or a number to YAML, not a glob: quote it as `- \"<glob>\"`"
    return ("" if v in _NULLS else v), None


def trap_frontmatter(text: str | None) -> tuple:
    """(closing line, problem, end) of a trap file's `---` frontmatter, lines 1-based. A frontmatter that never
    closes is no frontmatter: a later horizontal rule must not end it, so it is closed only by a `---` that follows
    lines a frontmatter can hold (FM_LINE: no blank line, no bold-led bullet; a `#` line is a YAML comment, so a
    heading with no blank line above it stays in the run), and the lines past that run are read for bullets as any
    text is. A blank line inside a frontmatter ends the run on purpose: the file then fails as unclosed, loudly,
    where letting the run go on to a later horizontal rule could hide plain bullets above it. END is the run's last line (the closing line when it closes), so a
    reader of bullets skips the paths' items either way. The problem is None when it closes and names a `paths:`
    key with a non-empty entry."""
    lines = (text or "").split("\n")
    if not lines or lines[0].strip() != "---":
        return 0, "no `---` frontmatter, so no `paths:` and the file would load into every session", 0
    end = 1
    for i, ln in enumerate(lines[1:], 2):
        if ln.strip() == "---":
            return i, _paths_problem(lines[1:i - 1]), i
        if not FM_LINE.match(ln):
            break
        end = i
    return 0, ("the `---` frontmatter never closes (a blank line or a line no frontmatter holds comes before its "
               "`---`; a later rule must not end it: the bullets past it are read as bullets)"), end


def trap_bullets(text: str | None, whole: bool = False) -> list:
    """(line number, key, bullet text) of each bullet under AGENTS.md's `## Traps`, or, WHOLE, of a trap file's
    every bullet past its `---` frontmatter (`# ` headings and prose between them end a bullet); key is its bold
    lead. Line numbers count the file's own lines, frontmatter included."""
    if not text:
        return []
    lines = text.split("\n")
    out, inside, cur = [], whole, None
    skip = trap_frontmatter(text)[2] if whole else 0   # the frontmatter's paths are no bullets, closed or not
    for i, ln in enumerate(lines, 1):
        if i <= skip:
            continue
        if ln.startswith("## ") and not whole:
            if cur:
                out.append(cur)
                cur = None
            inside = ln.strip() == "## Traps"
            continue
        if not inside:
            continue
        if ln.startswith("- "):
            if cur:
                out.append(cur)
            m = re.match(r"^- \*\*(.+?)\*\*", ln)
            cur = [i, (m.group(1) if m else ln[2:]).strip(), ln]
        elif cur and (ln.startswith(" ") or not ln.strip()):
            cur[2] += "\n" + ln
        elif cur:
            out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    return [tuple(x) for x in out]


def _trap_set(texts: dict) -> list:
    """[(path, line, key, body)] over {path: text} of AGENTS.md and trap files (a None text: absent there)."""
    return [(rel, ln, k, body) for rel, text in sorted(texts.items())
            for ln, k, body in trap_bullets(text, whole=is_trap_file(rel))]


def new_traps_in(base: dict, head: dict) -> list:
    """(path, line, key) of each bullet HEAD adds that names no `rule:` and says no `prose:`, over {path: text} of
    the change's AGENTS.md and trap files on each side: a bullet moved between them (the traps-scoped move, or a
    later one between files) keeps its key and is no new trap."""
    olds, heads = _trap_set(base), _trap_set(head)
    old, now = {k for *_, k, _ in olds}, {k for *_, k, _ in heads}
    gone = [body for *_, k, body in olds if k not in now]   # a base bullet whose lead HEAD no longer has
    return [(rel, ln, k) for rel, ln, k, body in heads if k not in old and not TRAP_MECHANISM.search(body)
            # an old bullet with its lead edited, not a new trap: the same text, near enough
            and not any(difflib.SequenceMatcher(None, body, g).ratio() >= 0.8 for g in gone)]


def traps_section(text: str | None) -> str:
    """AGENTS.md's `## Traps` section, heading to the next `## ` ('' with none)."""
    sec = (text or "").split("\n## Traps\n", 1)
    return sec[1].split("\n## ", 1)[0] if len(sec) == 2 else ""


def traps_added_to_index(base_text: str | None, head_text: str | None, base_files: tuple = ()) -> list:
    """(line, key) of each bullet HEAD adds under AGENTS.md's Traps once that section is the trap files' index: a
    trap goes in the file whose paths it is about. The section is an index when the base's or HEAD's names
    `.claude/rules/traps-`, or when the base holds any trap file (BASE_FILES: its paths): a branch that deletes the
    index rows must not turn the section back into a place for bullets. A repo whose Traps are still its bullets
    (no index, no trap file) is judged by new_traps_in alone."""
    index = (TRAP_INDEX in traps_section(base_text) or TRAP_INDEX in traps_section(head_text)
             or any(is_trap_file(p) for p in base_files))
    if not index:
        return []
    old = {k for _, k, _ in trap_bullets(base_text)}
    return [(ln, k) for ln, k, _ in trap_bullets(head_text) if k not in old]


def trap_index_rows(agents_text: str | None) -> set:
    """The paths in the first cell of each table row of AGENTS.md's Traps section: the files the index names."""
    out = set()
    for ln in traps_section(agents_text).split("\n"):
        cells = ln.split("|")
        if ln.startswith("|") and len(cells) > 2:
            out.add(cells[1].strip().strip("`").strip())
    return out


def trap_file_problems(texts: dict, agents_text: str | None) -> list:
    """(path, why) for each trap file in {path: text} whose form is wrong: no closed `paths:` frontmatter (it would
    load into every session) or no row in AGENTS.md's Traps index (a Codex or Antigravity session, which reads
    AGENTS.md and not `.claude/rules`, would never open it), and each index row naming a trap file TEXTS lacks (a
    dead row points a session at nothing). TEXTS holds every trap file at the judged tree."""
    rows = trap_index_rows(agents_text)
    out = [(row, "AGENTS.md's Traps index names it, and the tree holds no such file")
           for row in sorted(rows) if is_trap_file(row) and texts.get(row) is None]
    for rel in sorted(texts):
        if not is_trap_file(rel) or texts[rel] is None:
            continue
        why = trap_frontmatter(texts[rel])[1]
        if why:
            out.append((rel, why))
        if rel not in rows:
            out.append((rel, "no row in AGENTS.md's Traps index table, so a session that reads AGENTS.md alone never "
                             "opens it"))
    return out


# ---------------------------------------------------------------- the base

def resolve_base(root: str, base: str, env: dict) -> tuple:
    """(ref or None, what was decided, in words). None: no base to compare against, hard rules only."""
    if base != "auto":
        return base, "--base %s" % base
    try:
        if git(root, "rev-parse", "--is-inside-work-tree").strip() != "true":
            return None, "auto: not a git checkout"
    except (GitError, subprocess.TimeoutExpired):
        return None, "auto: not a git checkout"
    try:
        contract = git(root, "cat-file", "-t", "HEAD:AGENTS.md", ok=(0, 128)).strip() == "blob"
    except (GitError, subprocess.TimeoutExpired):
        contract = False
    if not contract:
        # the public twin carries no AGENTS.md (the root contract is private): its pull request is a publish of
        # everything since the last one, never one change, so it is judged by the hard rules, not ratcheted
        return None, "auto: a published copy (no AGENTS.md at HEAD) is judged by its tree, not its publish's diff"
    if env.get("GITHUB_EVENT_NAME") == "pull_request":
        try:
            parents = git(root, "rev-list", "--parents", "-n", "1", "HEAD").split()
        except (GitError, subprocess.TimeoutExpired):
            parents = []
        # GitHub's test merge only: GITHUB_SHA names it. A head checkout (check-linux.yml's) whose tip is the branch's
        # own merge of main has two parents too, and HEAD^1 there is main's side, not the change
        if len(parents) == 3 and parents[0] == env.get("GITHUB_SHA"):
            return "HEAD^1", "auto: a pull request's merge commit, its base HEAD^1"
    try:
        shallow = git(root, "rev-parse", "--is-shallow-repository").strip() == "true"
    except (GitError, subprocess.TimeoutExpired):
        return None, "auto: not a git checkout"
    if shallow:
        return None, "auto: a shallow checkout (a push or the nightly at depth 1) has no base"
    pr_base = env.get("GITHUB_BASE_REF", "") if env.get("GITHUB_EVENT_NAME") == "pull_request" else ""
    if pr_base and pr_base != "main":
        # a head checkout (check-linux.yml's) of a pull request into another branch: its base is that branch
        try:
            git(root, "merge-base", "origin/" + pr_base, "HEAD")
            return "origin/" + pr_base, "auto: a pull request's head checkout, its base origin/%s" % pr_base
        except (GitError, subprocess.TimeoutExpired):
            pass
    try:
        git(root, "merge-base", "origin/main", "HEAD")
    except (GitError, subprocess.TimeoutExpired):
        return None, "auto: no origin/main to compare against"
    return "origin/main", "auto: a session's base, origin/main"
