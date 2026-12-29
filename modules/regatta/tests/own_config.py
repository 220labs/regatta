"""A suite's config dir is its own: a suite refuses one outside its temp root (builder-config-leak, 2026-11-12).

On 2026-11-12 a node's agy builder login was left with `wharf-runs/features` reading `laptop:codex` and
`wharf-runs/only` reading `codex` in its real config dir, beside a new `build-review-rounds`, and claimed no agy
build for about 31 h. wharf-runs' VendorTests writes exactly those keys (and `home`) in its setUpClass, with no
cleanup: test_vendor.py run by itself, outside test_vendor.sh, takes REGATTA_CONFIG and HOME from its caller, and a
vendor build's shell carries the builder's own. A python suite that takes its config dir from its caller calls
`own(root, runner)` before its first write: it exits 2 unless each of REGATTA_CONFIG and HOME is set and lies
inside `root` (the suite's temp root, links resolved), and `root` neither holds the login's own home nor holds or
lies in its live config dir; `extra` names a suite's other homes (test_vendor.py's CODEX_HOME). A shell suite makes
its own dir (`export REGATTA_CONFIG="$T/…"`, or a fixture function given `"$T/…"`).

    sys.path.insert(0, <core>/tests); import own_config; own_config.own(T, "test_x.sh")
    python3 own_config.py lint <suite>…     # the core check: a suite that writes a wharf-runs/ key into a
                                            #   config dir it never makes, as `<file>: <why>`; exit 1 on any
    python3 own_config.py inherits <suite>… # the python suites among them that take theirs from the caller
    python3 own_config.py writes <suite.sh>… # a shell suite's write into its config dir outside cfg_own, as
                                            #   `<file>:<line>: <text>` (suite-config-writes; see CFG_OWN below)
"""
import os
import pwd
import re
import sys

NAMES = ("REGATTA_CONFIG", "HOME")
KEY = "wharf-runs/"
PY_KEY = re.compile(r"""['"]wharf-runs(?:/|['"])""")   # "wharf-runs/only", or a path joined: / "wharf-runs" / "x"
# a python suite's read of its caller's config dir: os.environ["REGATTA_CONFIG"], .get("REGATTA_CONFIG"), Path(os.environ[…])
PY_READS = re.compile(r"""environ(?:\.get)?\s*[\[(]\s*['"]REGATTA_CONFIG['"]""")
PY_GUARD = re.compile(r"\bown_config\.own\(")
# a shell suite's write under the config dir it was handed: "$REGATTA_CONFIG/wharf-runs/…", ${REGATTA_CONFIG}, "$REGATTA_CONFIG"/wharf-runs
SH_WRITES = re.compile(r"""\$\{?REGATTA_CONFIG\}?"?/wharf-runs/""")
# …and the dir it makes: an export (never a one-command prefix) to a path under its
# own $T, or a fixture function given one (both export it: an assignment alone never reaches the tools a suite runs)
SH_MAKES = re.compile(r"""^\s*export\s+(?:[^#\n]*\s)?REGATTA_CONFIG=["']?\$\{?T\b"""
                      r"""|^[^#\n]*\b(?:fixture_config|keel_config)\s+["']?\$\{?T\b""", re.M)


def real_home():
    """This login's own home from passwd, never HOME (a suite has moved that into its root); None for a uid with no
    passwd entry (a bare container), where only the names-inside-root test can judge."""
    try:
        return os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        return None


def inside(path, root):
    """path is root or under it, judged by the folder itself as well as its spelling: on a case-insensitive volume
    a home spelled in another case is the same folder, and realpath keeps the case it was given."""
    if path == root or path.startswith(root.rstrip(os.sep) + os.sep):
        return True
    try:
        want = os.stat(root)
    except OSError:
        return False
    p = path
    while True:
        try:
            st = os.stat(p)
            if (st.st_dev, st.st_ino) == (want.st_dev, want.st_ino):
                return True
        except OSError:
            pass
        parent = os.path.dirname(p)
        if parent == p:
            return False
        p = parent


def problems(root, env=None, names=NAMES):
    """Why this suite may not write, or [] when every name is a folder of its own under root."""
    env = os.environ if env is None else env
    root = os.path.realpath(str(root))
    home = real_home()
    if root == os.sep:
        return ["its temp root is /"]
    if home is not None:
        live = os.path.realpath(os.path.join(home, ".config", "regatta"))   # a linked config folder resolves as root does
        if inside(home, root):
            return ["its temp root %s holds this login's home %s" % (root, home)]
        if inside(root, live) or inside(live, root):
            return ["its temp root %s is inside or holds this login's live config dir %s" % (root, live)]
    out = []
    for name in names:
        value = env.get(name) or ""
        if not value:
            out.append("%s is unset" % name)
        elif not inside(os.path.realpath(value), root):
            out.append("%s=%s is outside its temp root %s" % (name, value, root))
    return out


def own(root, runner, extra=()):
    """Exit 2 before any write unless REGATTA_CONFIG and HOME (and each of `extra`, a suite's other homes such as
    CODEX_HOME) are this suite's own (see the module's head)."""
    why = problems(root, names=NAMES + tuple(extra))
    if why:
        sys.stderr.write("%s: refused — %s. Run it through %s, which makes its own; a run outside it would write "
                         "its fixtures into that login's live config dir (builder-config-leak, 2026-11-12)\n"
                         % (os.path.basename(sys.argv[0]) or "suite", "; ".join(why), runner))
        sys.stderr.flush()
        os._exit(2)


def lint(path):
    """`<file>: <why>` for a suite that writes a wharf-runs/ key into a config dir it never makes, else None."""
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError as e:   # never fail open: an unreadable suite is a hit, not a crash that empties the list
        return "%s: unreadable (%s)" % (path, e.strerror or e)
    if path.endswith(".py"):
        if PY_KEY.search(text) and PY_READS.search(text) and not PY_GUARD.search(text):
            return "%s: takes REGATTA_CONFIG from its caller and names a %s key, with no own_config.own(T, …) " \
                   "before its writes" % (path, KEY)
    elif SH_WRITES.search(text) and not SH_MAKES.search(text):
        return "%s: writes $REGATTA_CONFIG/%s… and never makes REGATTA_CONFIG a dir under its own $T" % (path, KEY)
    return None


def inherits(path):
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return False
    return path.endswith(".py") and bool(PY_KEY.search(text) and PY_READS.search(text))


# --- a shell suite's write into its config dir goes through its cfg_own (suite-config-writes, 2026-11-18) ---
# On 2026-11-15 three runs of test_helm.sh's S7 block, extracted and run outside the suite, appended the suite's
# `yardhost:yard-alias` to a node login's live wharf-runs/ssh: the block wrote "$REGATTA_CONFIG/wharf-runs/ssh", its own
# dir inside the suite and the caller's live one outside it. A suite writes there through cfg_own, defined in the suite
# (the same line in each, as rm_own is): it prints "$REGATTA_CONFIG/<rel>" only while REGATTA_CONFIG lies under the
# suite's own $T, and otherwise refuses (a line on stderr, exit 1) and prints /dev/null/refused, under which every
# write fails, root's included. A block run outside the suite has no cfg_own (or no $T): a write straight into
# "$(cfg_own …)" fails, while one into a variable made from it and extended ("$NF/x") lands at /x, which only root can write.
#     printf 'x\n' > "$(cfg_own wharf-runs/only)"; mkdir -p "$(cfg_own lighthouse)"; KEY="$(cfg_own wharf-runs/k)"
#     python3 own_config.py writes <suite.sh>…   # each bare write as `<file>:<line>: <text>`; exit 1 on any
CFG_OWN = ('cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); '
           'case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; '
           'if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac '
           '&& case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac '
           '&& case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf \'%s\\n\' "$c${r:+/$r}"; return 0; fi; '
           'echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite\'s T ${t:-(unset)}" >&2; '
           'echo /dev/null/refused; return 1; }')
CONFIG = "REGATTA_CONFIG"
# a command that writes: every operand a target, or only its last (cp a b writes b, reads a)
WRITES_ALL = {"mkdir", "touch", "tee", "rm", "rmdir", "chmod", "truncate", "mv", "sedi"}
WRITES_LAST = {"cp", "ln", "install", "rsync"}
STOP = set(";&|()<>\n")


HEREDOC = re.compile(r"<<(-?)[ \t]*\\?(['\"]?)([A-Za-z_][\w.-]*)\2")   # <<EOF, <<-'EOF', <<"EOF", <<\EOF


def lex(text):
    """Per character: its class ('c' code, 'q' quoted or ${…} data, 'h' a heredoc body, 'm' a comment) and its
    command-substitution depth. Enough of bash for a suite's text: quotes, $( ), backticks, ${ }, heredocs, comments."""
    n = len(text)
    cls, dep = ["c"] * n, [0] * n
    stack = []                       # entries: ['$', parens] for $( ), ['a', parens] for a bare (( )), ['`'], ['"'], ['{', braces]
    heredocs = []                    # (terminator, strip tabs) waiting for the line's end
    i = 0

    def depth():
        return sum(1 for s in stack if s[0] in "$`")

    def code():
        return not stack or stack[-1][0] in "$`a"

    while i < n:
        ch = text[i]
        dep[i] = depth()
        if code():
            if ch == "\\":
                if i + 1 < n:
                    dep[i + 1] = dep[i]
                i += 2
                continue
            if ch == "'" or (ch == "$" and text[i + 1:i + 2] == "'"):
                j = i + (2 if ch == "$" else 1)
                while j < n and text[j] != "'":
                    j += 2 if (ch == "$" and text[j] == "\\") else 1
                for k in range(i, min(j + 1, n)):
                    cls[k], dep[k] = "q", dep[i]
                i = j + 1
                continue
            if ch == "#" and (i == 0 or text[i - 1] in " \t\n;&|(") :
                j = text.find("\n", i)
                j = n if j < 0 else j
                for k in range(i, j):
                    cls[k], dep[k] = "m", dep[i]
                i = j
                continue
            if ch == '"':
                cls[i] = "q"
                stack.append(['"'])
                i += 1
                continue
            if ch == "`":
                if stack and stack[-1][0] == "`":
                    stack.pop()
                else:
                    stack.append(["`"])
                i += 1
                continue
            if text.startswith("$(", i):
                stack.append(["$", 1, text.startswith("$((", i)])
                dep[i + 1] = depth()
                i += 2
                continue
            if text.startswith("${", i):
                cls[i] = "q"
                stack.append(["{", 1])
                i += 2
                continue
            if text.startswith("((", i) and (i == 0 or text[i - 1] in " \t\n;&|(!"):   # a bare (( )): its << is a shift
                stack.append(["a", 2, True])
                i += 2
                continue
            if ch == "(" and stack and stack[-1][0] in "$a":
                stack[-1][1] += 1
            elif ch == ")" and stack and stack[-1][0] in "$a":
                stack[-1][1] -= 1
                if stack[-1][1] == 0:
                    stack.pop()   # the closing ) keeps its inner depth: a $( ) argument never ends the command
            if text.startswith("<<<", i):   # a here-string, never a heredoc
                i += 3
                continue
            m = HEREDOC.match(text, i)
            if m and not any(len(s) > 2 and s[2] for s in stack):
                heredocs.append((m.group(3), m.group(1) == "-"))
                i = m.end()
                continue
            if ch == "\n" and heredocs:
                j = i + 1
                for word, strip in heredocs:
                    while j < n:
                        e = text.find("\n", j)
                        e = n if e < 0 else e
                        line = text[j:e]
                        for k in range(j, e):
                            cls[k], dep[k] = "h", dep[i]
                        j = e + 1
                        if (line.lstrip("\t") if strip else line) == word:
                            break
                heredocs = []
                i = j
                continue
            i += 1
            continue
        top = stack[-1]
        cls[i] = "q"
        if ch == "\\" and top[0] != "'":
            if i + 1 < n:
                cls[i + 1], dep[i + 1] = "q", dep[i]
            i += 2
            continue
        if top[0] == '"':
            if ch == '"':
                stack.pop()
            elif text.startswith("$(", i):
                stack.append(["$", 1, text.startswith("$((", i)])
                cls[i] = "c"
                if i + 1 < n:   # its ( is the substitution's code, never a word's end outside it
                    cls[i + 1], dep[i + 1] = "c", depth()
                i += 2
                continue
            elif ch == "`":
                stack.append(["`"])
            elif text.startswith("${", i):
                stack.append(["{", 1])
                if i + 1 < n:
                    cls[i + 1], dep[i + 1] = "q", dep[i]
                i += 2
                continue
        elif top[0] == "{":
            if ch == "'" or text.startswith("$'", i):   # a quoted } or " never ends ${…}: bash skips the run
                j = i + (2 if ch == "$" else 1)
                while j < n and text[j] != "'":
                    j += 2 if (ch == "$" and text[j] == "\\") else 1
                for k in range(i, min(j + 1, n)):
                    cls[k], dep[k] = "q", dep[i]
                i = j + 1
                continue
            if ch == "{":
                top[1] += 1
            elif ch == "}":
                top[1] -= 1
                if top[1] == 0:
                    stack.pop()
            elif ch == '"':
                stack.append(['"'])
            elif text.startswith("$(", i):
                stack.append(["$", 1, text.startswith("$((", i)])
                cls[i] = "c"
                if i + 1 < n:
                    cls[i + 1], dep[i + 1] = "c", depth()
                i += 2
                continue
        i += 1
    return cls, dep


def words_from(text, cls, dep, i, d):
    """The shell words from i on, to the end of the simple command at depth d: [(start, word)…]; a redirect and its
    target are passed over."""
    out, n = [], len(text)
    while i < n:
        while i < n and text[i] in " \t" and cls[i] == "c":
            i += 1
        if i >= n or (cls[i] == "c" and dep[i] <= d and text[i] in STOP) or cls[i] in "hm":
            if i < n and text[i] in "<>" and cls[i] == "c" and dep[i] <= d:
                i = redirect_target(text, cls, dep, i, d)[1]
                continue
            return out
        s = i
        while i < n and not (cls[i] == "c" and dep[i] <= d and (text[i] in " \t" or text[i] in STOP)) and cls[i] not in "hm":
            if text[i] == "\\" and cls[i] == "c":
                i += 1
            i += 1
        if i < n and text[i] in "<>" and cls[i] == "c" and FD_WORD.fullmatch(text[s:i]):
            continue   # 2>/dev/null's 2, {fd}<>'s {fd}: the redirect's, never an operand
        out.append((s, text[s:i]))
    return out


REDIR = re.compile(r"(?:\d|&)?(>\||>>?|<>|<(?![<(]))")   # >| before >>?, whose > would leave the | a command stop;
# a plain < reads, but its file is the redirect's and never a command's last operand
FD_WORD = re.compile(r"\d+|\{\w+\}")


def redirect_target(text, cls, dep, i, d):
    """(target word or None, the index past it) for a redirect operator at i."""
    m = REDIR.match(text, i)
    if not m:
        return None, i + 1
    j = m.end()
    if text[j:j + 1] == "(":   # >(…)
        return None, j + 1
    if text[j:j + 1] == "&":   # >&2, >&-, <&3 duplicate a descriptor; >&word writes word, as &> does
        ws = words_from(text, cls, dep, j + 1, d)
        if not ws or re.fullmatch(r"\d+-?|-", ws[0][1]) or m.group(1) != ">":
            return None, (ws[0][0] + len(ws[0][1])) if ws else j + 1
        s, w = ws[0]
        return (s, w), s + len(w)
    ws = words_from(text, cls, dep, j, d)
    if not ws:
        return None, j
    s, w = ws[0]
    return (s, w), s + len(w)


def ref_re(names):
    return re.compile(r"\$\{?(?:%s)(?![\w])" % "|".join(re.escape(x) for x in sorted(names)))


ASSIGN_AT = re.compile(r"(?:(?:export|local|readonly|declare)\s+(?:-\w+\s+)?)?([A-Za-z_]\w*)=")


def config_names(text, cls, dep):
    """REGATTA_CONFIG and every variable a suite builds from it (or from another such), to a fixpoint; one built
    through cfg_own is the suite's own."""
    pairs = []
    for m in ASSIGN_AT.finditer(text):
        a = m.start(1)
        if cls[a] != "c" or (a and text[a - 1] not in " \t\n;&|(" and not text[:a].rstrip().endswith(("export", "local", "readonly", "declare"))):
            continue
        ws = words_from(text, cls, dep, m.end(), dep[a])
        val = text[m.end():ws[0][0] + len(ws[0][1])] if ws and ws[0][0] == m.end() else ""
        pairs.append((m.group(1), val))
    names = {CONFIG}
    while True:
        pat = ref_re(names)   # a path that starts at one: "$REGATTA_CONFIG/x", ${C}/x, $C — never a command's output
        more = {k for k, v in pairs if k not in names and pat.match(v.lstrip('"'))}
        if not more:
            return names
        names |= more


def write_targets(text):
    """Each word a suite's command or redirect writes that names its config dir (or a variable built from it)
    outside cfg_own: [(index of the command or operator, index of the word, the word)…]."""
    text = text.replace(CFG_OWN, " " * len(CFG_OWN))   # its own local c, read from REGATTA_CONFIG, is no path
    cls, dep = lex(text)
    pat = ref_re(config_names(text, cls, dep))
    out = []
    for i, ch in enumerate(text):
        if cls[i] != "c":
            continue
        if ch in "<>" and (i == 0 or text[i - 1] not in "<>"):
            k = i - 1 if i and text[i - 1] in "0123456789&" and cls[i - 1] == "c" else i
            tgt, _ = redirect_target(text, cls, dep, k, dep[i])
            if tgt and (ch == ">" or text.startswith("<>", i)) and pat.search(tgt[1]):   # <> opens for writing too
                out.append((i, tgt[0], tgt[1]))
            continue
        if i and text[i - 1] not in " \t\n;&|({!`":
            continue
        m = WORD.match(text, i)
        if not m or m.group(0) not in WRITES_ALL | WRITES_LAST | {"sed"} or text[m.end():m.end() + 1] not in " \t":
            continue
        name = m.group(0)
        args = words_from(text, cls, dep, m.end(), dep[i])
        if name == "sed" and not any(w.startswith("-i") for _, w in args):
            continue
        ops = [(s, w) for s, w in args if not w.startswith("-")]
        for s, w in (ops[-1:] if name in WRITES_LAST else ops):
            if pat.search(w):
                out.append((i, s, w))
    return out


WORD = re.compile(r"[a-z]+")


SOURCES_FIXTURE = re.compile(r"^[ \t]*(?:\.|source)[ \t][^#\n]*config_fixture\.sh", re.M)


def undefined(path):
    """The first line that calls cfg_own in a suite that neither holds its line nor sources a config_fixture.sh beside
    it that does, else 0."""
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return 0
    if CFG_OWN in text:
        return 0
    if SOURCES_FIXTURE.search(text):   # a fixture beside the suite that holds the line (wharf-runs' and helm's do)
        try:
            if CFG_OWN in open(os.path.join(os.path.dirname(path), "config_fixture.sh"), encoding="utf-8").read():
                return 0
        except OSError:
            pass
    m = re.search(r"\$\(cfg_own\b", text)
    return text.count("\n", 0, m.start()) + 1 if m else 0


def bare_writes(path):
    """Each line of a suite that writes into its config dir outside cfg_own, as (line, text)."""
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError as e:   # never fail open: an unreadable suite is a hit, as lint's
        return [(0, "unreadable (%s)" % (e.strerror or e))]
    lines, out = text.split("\n"), []   # never splitlines: it also breaks at U+2028, and the numbers count \n
    for n in sorted({text.count("\n", 0, i) + 1 for i, _, _ in write_targets(text)}):
        out.append((n, lines[n - 1].strip()[:160]))
    return out

_HERE = os.path.dirname(os.path.realpath(__file__))
# Read-only check-line linters beside own_config.py, never fixture-writing suites: overlay_refs.py (on
# autofinish_exclude) reads wharf-runs/launcher-bin from the caller's live REGATTA_CONFIG and never writes.
_LINTERS = frozenset((os.path.realpath(os.path.join(_HERE, "overlay_refs.py")),))

if __name__ == "__main__":
    verb = sys.argv[1]
    files = [f for f in sys.argv[2:]
             if os.path.basename(f) != "own_config.py" and os.path.realpath(f) not in _LINTERS]   # own patterns / linters, not suites
    if verb == "lint":
        hits = [h for h in map(lint, files) if h]
        if hits:
            print("\n".join(hits))
        sys.exit(1 if hits else 0)
    if verb == "writes":
        hits = []
        for f in files:
            if f.endswith(".sh"):
                hits += ["%s:%d: %s" % (f, n, line) for n, line in bare_writes(f)]
                if undefined(f):
                    hits.append("%s:%d: calls cfg_own and never defines it (own_config.CFG_OWN, or a config_fixture.sh "
                                "that does)" % (f, undefined(f)))
        if hits:
            print("\n".join(hits))
        sys.exit(1 if hits else 0)
    if verb == "inherits":
        for f in files:
            if inherits(f):
                print(f)
        sys.exit(0)
    sys.exit("own_config.py: lint|writes|inherits <suite>…")
