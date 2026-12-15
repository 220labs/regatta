"""A suite's own check, has, hasnt, lacks or assert_has that skips the shared guard (issue [suite-local-helpers]).

The shared suite library (lib/suite.sh) fails a call whose arguments broke (other than three, no description, an
empty needle) through `broke`, where the bare helpers printed `ok`. A suite that keeps its own copy, because it
prints differently, keeps the guard by starting its body with `broke [--first] <its name> "$@" && { …; }`, the
braces counting the failure in one of the suites' counters (`fails`, `fail`, `rc`, `failed`, `failed_checks`), after
a quiet-mode return at most. This lists each copy that does not, as `<file>:<line>: <name>`; a file that calls `broke` and loads no
library (its own `_SL` line, `lib/suite.sh` or wharf-runs' `config_fixture.sh`), where the guard would be a
"command not found" that fails nothing, as `<file>: calls broke, loads no suite.sh`; and a file it cannot read as
`<file>: unreadable (<why>)`. A function of the same name that is no assertion (a predicate) carries
`# broke: <why>` on its line. Definitions are read as `name() {`, `name() (`, `function name {` and with the brace
on the next line (a bare `name()` whose next line opens no brace is a call); qualitylib's pasted-helper reads fewer.

    python3 suite_helpers.py <suite.sh>…
"""
import re
import sys

NAMES = ("check", "has", "hasnt", "lacks", "assert_has")
_N = "|".join(NAMES)
DEF = re.compile(r"^\s*(?:function\s+(%s)\s*(?:\(\))?|(%s)\s*\(\))\s*([{(].*)?$" % (_N, _N))
FIRST = re.compile(r"^\{\s*(?:\[[^]]*\]\s*\|\|\s*return\s+0\s*;\s*)?broke\s+(?:--first\s+)?(%s)\s+\"\$@\"\s*&&\s*"
                   r"\{([^}]*)\}" % _N)
COUNTS = re.compile(r"(?:^|[;{])\s*(?:fails|fail|rc|failed|failed_checks)\+?=")
LOADS = re.compile(r"""(?:^|[;&|]\s*|\s)(?:\.|source)\s+"?(?:\$_SL\b|[^;]*lib/suite\.sh|[^;]*config_fixture\.sh)""")
CALLS = re.compile(r"\bbroke\s+(?:--first\s+)?(?:%s)\s+\"\$@\"" % _N)   # the guard's call, not the word in a case's text
TAIL = re.compile(r"\s+#.*$")


def body_start(lines, i, rest):
    """The definition's text from its `{` on, the first statement joined to it when it sits on the next line; None
    for a bare `name()` whose next line opens no brace (a call, a heredoc's text)."""
    j = i
    if rest is None:                       # `check()` alone: the brace opens the next line
        j += 1
        if j >= len(lines):
            return None
        rest = lines[j].strip()
        if not rest.startswith(("{", "(")):
            return None
    rest = TAIL.sub("", rest.strip())
    while rest == "{" and j + 1 < len(lines):   # the first statement after comment and blank lines
        j += 1
        nxt = lines[j].strip()
        if nxt and not nxt.startswith("#"):
            rest = "{ " + nxt
    return rest


def flagged(path):
    lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
    for i, line in enumerate(lines):
        m = DEF.match(line)
        if not m or "# broke:" in line:
            continue
        name = m.group(1) or m.group(2)
        start = body_start(lines, i, m.group(3))
        if start is None:
            continue
        f = FIRST.match(start)
        if not f or f.group(1) != name or not COUNTS.search(f.group(2)):
            yield "%s:%d: %s" % (path, i + 1, name)
    code = [TAIL.sub("", l) for l in lines if not l.lstrip().startswith("#")]
    if any(CALLS.search(l) for l in code) and not any(LOADS.search(l) for l in code):
        yield "%s: calls broke, loads no suite.sh" % path


def main(paths):
    for p in paths:
        if p.endswith("/lib/suite.sh"):
            continue
        try:
            for row in flagged(p):
                print(row)
        except OSError as e:
            print("%s: unreadable (%s)" % (p, e.strerror or e))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
