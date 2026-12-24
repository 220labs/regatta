"""secrets_guard's out kind: a session inside a confidential scope sends nothing out by a listed command.

The fence keeps a session that started outside a confidential scope from reading into it. This is the other
half (cr-s2-redo, docs/cr-s2-redo-2026-12-22.md): a session inside one is refused a closed list of commands that
send text out and name no file path. Everything else passes, and the guard's other walls still judge the call.
It stops an accident, a tool run as documented, not intent.

Listed (TOOLS), each matched by its file name, bare, by path, after a shell or an interpreter, or as
`regatta <tool>`, or through a variable the same command set to one of these or to `$(regatta which <tool>)`:
- `bulletin.py --post` (every session on the host reads the bulletin; --list and --prune pass)
- `knowledge-commit`, in any form but its usage (it writes in the owner's vault or layer)
- `pbcopy` (the clipboard)
- `hail` with --text or --file (its mailbox and subscription verbs pass)
A tool another tool runs is never seen, so `scope-pass record`, which commits through knowledge-commit, passes.

Inside is what secrets_guard's fences() decides, handed here as [(scope, its folders)]. The hook loads this file
inside fence(), only for such a session's Bash call that no inward rule refused: a copy that is missing, broken or
raises costs this rule alone. It never imports secrets_guard, whose second copy would forget that the budget ran
out: the hook hands its own names over as `g` (its Helpers), TEXT_ONLY among them. Past the budget the same rules
stand, as they need the text alone.

Accepted misses, none worth a rule until fence.log or a scan shows it: a script that posts by itself, `find -exec`,
code piped into a shell, a substitution in an unquoted heredoc that is data, an unusual spelling of a listed tool, a
wrapper the guard does not unwrap (`caffeinate`, `stdbuf`, `time -p`), a tool run on another host through `ssh`,
arguments that only xargs' input holds or that follow a `<(…)`, a variable set to a listed tool and then to something
else on a line that may not run (`[ -x "$H" ] || H=true`), in a subshell, a pipeline or a function, or by `for`,
`read` or `unset`: the last value set by `=` in the text stands, and may refuse as well as miss. Accepted refusals of
nothing: `pbcopy` in a case pattern written `(pbcopy)` or anywhere but last among its alternatives (`pbcopy|x)`),
first in an extglob (`!(pbcopy)`), as a word after an unquoted `${x:+(…)}`, a listed tool's path right after a `<(…)`,
and one in a heredoc whose delimiter is not a plain name (`<<'END OF FILE'`). Text this reader cannot read whole,
whose command word is a `$…` it cannot tell, or that hands a listed tool a list (`"$@"`, `"${a[@]}"`), a variable
set to its sending flag or that flag in a `${x:+…}`, passes, and is counted (`out?`) where it names a listed tool.
"""
import os
import re
import shlex

from secrets_shell import HEREDOC, is_redirect, segments_with_seps

ASSIGN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)
CHANGES = re.compile(r"^([A-Za-z_]\w*)(?:\[[^\]]*\]\+?|\+)=")   # `x+=…`, `a[i]=…`
SHELL_CODE = re.compile(r"^-[A-Za-z]*c[A-Za-z]*$")   # its -e is errexit
SHELL_CHECK = re.compile(r"^-[A-Za-z]*n[A-Za-z]*$")   # a syntax check runs nothing
SHELL_STDIN = re.compile(r"^-[A-Za-z]*s[A-Za-z]*$")
SHELL_VALUE = re.compile(r"^([-+][A-Za-z]*[oO]|--rcfile|--init-file)$")   # `-o pipefail`, `-euo pipefail`
STDIN = ("-", "/dev/stdin", "/dev/fd/0")
# code, the next word or in the same one (`-ne'print'`); not past a letter that takes its own value (`-Mre`, `-uWdefault`)
INTERP_CODE = re.compile(r"^(-I?[A-HJ-LN-VYZa-ln-qs-z0-9]*?[ce].*|--eval.*|--print.*)$", re.S)
HELD = re.compile("\x01([0-9]+)\x01")   # what the text pass took out, by number
ESCAPE = re.compile(r"\\(.)", re.S)   # in `$'…'`
BLANK = (" ", "\t", "\n")
PATTERN = "\x02"   # stands for the `)` that ends a `case` pattern
ARRAY = re.compile(r"^[A-Za-z_]\w*(\[.*\])?\+?=$")   # the word before an array's `(`
# where a command may start: `case` and `[[` are the shell's own words only there
STARTS = re.compile(r"(?:^|[;&|\n{!]|(?<!=)\(|(?<![\w-])(?:if|then|do|else|elif|while|until))[ \t]*$")
OPENS = re.compile(r"(case|\[\[)(?=\s)|(esac)(?![\w-])")
DECLARES = ("export", "readonly", "local", "declare", "typeset")
VARIABLE = re.compile(r"^\$(?:(\w+)|\{(\w+)\})$")
LIST = re.compile(r"^\$(?:[@*]$|\{(?:[@*]|\w+\[[@*]\]))")   # `$@`, `${@:2}`, `${args[@]}`
# `$(regatta which hail)`, `$(command -v hail 2>/dev/null)`, or in backticks: the tool it prints the path of
WHICH = re.compile(r"^(?:\$\(|`)(?:[^;|&\n]*\s)?(?:which|command\s+-v)\s+([\w.-]+)\s*(?:2>\s*/dev/null\s*)?[)`]$")
DEPTH = 3   # shells inside shells, as the guard's own readers go

REASON = ("⛔ `{what}`: this session is inside confidential scope `{scope}`, and that would send its text outside. "
          "Nothing was sent. To hand work out, write a brief and run `pickup seed --from {scope} --repo <open repo> "
          "--file <brief> <topic>`; it is reviewed on the way. Do not retry it another way; if it must go out as it "
          "is, leave it for {owner}.")


def _bulletin(args):
    return "bulletin.py --post" if "--post" in args else None


def _knowledge_commit(args):
    return "knowledge-commit" if args and args[0] not in ("-h", "--help") else None


def _pbcopy(args):
    return "pbcopy"


def _hail(args):
    return next(("hail " + o for o in ("--text", "--file") if o in args), None)


# the closed list: a tool's file name -> what its arguments would send (the refusal's word for it), or None
TOOLS = {"bulletin.py": _bulletin, "knowledge-commit": _knowledge_commit, "pbcopy": _pbcopy, "hail": _hail}
SENDS = {"--post", "--text", "--file"}   # the flags those look for
DEFAULT = re.compile(r"\$\{\w+:?-")   # what stands before a variable's default, which may be a tool's name
NAMED = re.compile(r"(?<![\w.-])(%s)(?![\w.-])" % "|".join(map(re.escape, TOOLS)))


def _assignments(words, verb):
    """{name: value} set in front of the command whose own word is `verb`: `X=1 env Y=2 …`, `env -S 'X=1 …'`."""
    out, words = {}, list(words)
    while words and words[0] != verb:
        w = words.pop(0)
        if w in ("-S", "--split-string") and words or w.startswith("--split-string="):
            text = w.split("=", 1)[1] if "=" in w else words.pop(0)
            try:
                words = shlex.split(text) + words
            except ValueError:
                words = text.split() + words
            continue
        m = ASSIGN.match(w)
        if m:
            out[m.group(1)] = m.group(2)
    return out


class _Text:
    """One quote-aware pass over a command, before main's splitter: comments dropped, and each `$(…)`, backtick body and
    heredoc body taken out and held by number, so each is read where it stands; a continued line joined, and a `case`
    pattern's `)` told from a subshell's. `whole`: everything opened was closed."""

    def __init__(self, cmd):
        self.s, self.held, self.whole = re.sub("[\x01\x02]", "", cmd), [], True
        self.text = self.read(0, False)[0]

    def hold(self, body, source):
        self.held.append((body, source))
        return "\x01%d\x01" % (len(self.held) - 1)

    def heredocs(self, i, waiting):
        """The index past the bodies that start at I, the line after their openers."""
        for n, dash, delim in waiting:
            body, closed = [], False
            while i < len(self.s) and not closed:
                end = self.s.find("\n", i)
                end = len(self.s) if end < 0 else end
                line, i = self.s[i:end], end + 1
                closed = (line.lstrip("\t") if dash else line) == delim
                if not closed:
                    body.append(line)
            self.held[n] = ("\n".join(body), "")
            self.whole = self.whole and closed
        waiting.clear()
        return i

    def arithmetic(self, i, bare):
        """(what stands for the arithmetic whose text starts at I, past its `((`, the index past it), or None where
        that `((` opens a subshell in a subshell or a substitution: `((cmd) …)`; a BARE one never closed is that too."""
        s, depth, end, first = self.s, 2, i, 0
        while end < len(s) and depth:
            depth += {"(": 1, ")": -1}.get(s[end], 0)
            end += 1
            first = first or (end if depth == 1 else 0)
        if depth and bare or not depth and first != end - 1:
            return None
        self.whole = self.whole and not depth
        out = "0 " if bare else "0"   # its `<<` opens nothing, a substitution in it still runs
        while i < end:
            got, i = self.dollar(i) if s[i] == "`" or s.startswith("$(", i) else ("", i + 1)
            out += got
        return out + (" ;" if bare else ""), max(i, end)   # a bare one is a command: `for ((…)) do x` runs x

    def dollar(self, i):
        """(what stands for the substitution at I, the index past it)."""
        s, kept = self.s, len(self.held)
        sum_ = self.arithmetic(i + 3, False) if s.startswith("$((", i) else None
        if sum_:
            return sum_
        if s[i] == "`":
            end = i + 1
            while end < len(s) and s[end] != "`":
                end += 2 if s[end] == "\\" else 1
            code = re.sub(r"\\([`$\\])", r"\1", s[i + 1:end])
        else:
            end = self.read(i + 2, True)[1]
            code = s[i + 2:end]
        del self.held[kept:]   # the body is read again as a command of its own
        self.whole = self.whole and end < len(s)
        return self.hold(code, s[i:end + 1]), end + 1

    def read(self, i, inner):
        """(the text from I on, the index it stops at): the end, or with INNER the `)` that closes a `$(`."""
        s, out, quoted, waiting = self.s, [], False, []
        nest = [""]   # what is open here, innermost last: "(", "${", "case" or "[["
        while i < len(s):
            ch, step = s[i], 1
            if s.startswith("\\\n", i):   # a continued line is one line
                i += 2
                continue
            if ch == "\\":
                step = 2
            elif ch == "`" or s.startswith("$(", i):
                got, i = self.dollar(i)
                out.append(got)
                continue
            elif ch == '"':
                quoted = not quoted
            elif quoted:
                pass
            elif s.startswith("$'", i):   # its `\'` ends nothing: put out as a plain quote, which the splitter reads
                end = i + 2
                while end < len(s) and s[end] != "'":
                    end += 2 if s[end] == "\\" else 1
                self.whole = self.whole and end < len(s)
                out.append(shlex.quote(ESCAPE.sub(lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), s[i + 2:end])))
                i = end + 1
                continue
            elif ch == "'":
                end = s.find("'", i + 1)
                step = (end if end >= 0 else len(s)) + 1 - i
            elif s.startswith("${", i):
                nest.append("${")
                step = 2
            elif nest[-1] == "${":   # to its `}` nothing is a comment, a heredoc or a bracket
                if ch == "}":
                    nest.pop()
            # inside a word `#` is no comment, by what was put out last; a `[[` pattern holds `(#` and `|#`
            elif ch == "#" and (not out or out[-1] in BLANK or (out[-1] in tuple(";&|()") and "[[" not in nest)):
                end = s.find("\n", i)
                i = end if end >= 0 else len(s)
                continue
            elif OPENS.match(s, i) and STARTS.search("".join(out[-12:])):
                word = OPENS.match(s, i).group()
                step = len(word)
                if word != "esac":
                    nest.append(word)
                elif nest[-1] == "case":
                    nest.pop()
            elif s.startswith("]]", i) and nest[-1] == "[[" and out[-1] in BLANK:
                nest.pop()
                step = 2
            elif s.startswith("<<<", i):
                step = 3
            elif s.startswith("<<", i) and HEREDOC.match(s, i):
                m = HEREDOC.match(s, i)
                out.append("<< " + self.hold("", ""))
                waiting.append((len(self.held) - 1, m.group(1), m.group(3) or m.group(5)))
                i = m.end()
                continue
            elif ch == "\n" and waiting:
                out.append(ch)
                i = self.heredocs(i + 1, waiting)
                continue
            elif ch == "(":
                before = "".join(out[-12:])
                sum_ = self.arithmetic(i + 2, True) if s.startswith("((", i) and (
                    STARTS.search(before) or re.search(r"(?<![\w-])for[ \t]*$", before)) else None
                if sum_:
                    out.append(sum_[0])
                    i = sum_[1]
                    continue
                nest.append(ch)
            elif ch == ")" and nest[-1] == "case":
                out += [" ", PATTERN, ";"]
                i += 1
                continue
            elif ch == ")":
                if inner and nest == [""]:
                    break
                if nest[-1] == "(":
                    nest.pop()
                    if s.startswith((")<", ")>", ")&>"), i):   # the splitter would read `)>` as one word
                        out += [ch, " "]
                        i += 1
                        continue
            out.append(s[i:i + step])
            i += step
        self.whole = self.whole and not waiting and nest == [""]
        return "".join(out), min(i, len(s))


def _given(g, name, rest):
    """What a shell or an interpreter called NAME runs, by its words: ("script", its index in REST), ("code", its
    index, a shell's only), or ("stdin", None); (None, None) for a module, an interpreter's code or `bash -n`."""
    shell, code, stdin, i = name in g.SHELL, False, False, 0
    while i < len(rest) and rest[i][:1] in ("-", "+") and rest[i] != "-":
        w, i = rest[i], i + 1
        if w == "--":
            break
        if shell and SHELL_CHECK.match(w):
            return None, None
        if shell:
            code, stdin = code or bool(SHELL_CODE.match(w)), stdin or bool(SHELL_STDIN.match(w))
            i += bool(SHELL_VALUE.match(w))
        elif w == "-m" or INTERP_CODE.match(w) or name == "php" and w.startswith("-r"):   # elsewhere -r loads a file
            return None, None
        else:   # `-I` takes a folder for perl and ruby, none for python
            i += w in g.INTERP_VALUE_OPTS and not (w == "-I" and name.startswith("python"))
    if code:
        return "code", i
    return ("stdin", None) if stdin or i >= len(rest) or rest[i] in STDIN else ("script", i)


def _own(g, words):
    """WORDS from the command's own on: keywords and `function name` in front of it gone, in any order."""
    i = 0
    while i < len(words) and (words[i] in g.KEYWORDS or words[i] == "function"):
        i += 2 if words[i] == "function" else 1
    return words[i:]


def _set_by(g, plain):
    """{name: value} a simple command leaves set in its shell: `X=1`, `if X=…`, `export X=1`; {} when it runs one."""
    words = list(plain)
    while words and words[0] in g.KEYWORDS:
        words.pop(0)
    if words and words[0] in DECLARES:
        words = [w for w in words[1:] if ASSIGN.match(w)]
    found = [ASSIGN.match(w) for w in words]
    return {m.group(1): m.group(2) for m in found} if all(found) else {}


def _plain(word):
    """WORD with each substitution in it as a bare `$`, so nothing inside one reads as WORD's own."""
    return HELD.sub("$", _Text(word).text) if "$(" in word or "`" in word else word


def _bare(word):
    """_plain(WORD) with each `${…}` as a bare `$` too: a default's path (`${H:-/x/hail}`) is not WORD's own."""
    word = _plain(word)
    for _ in range(DEPTH):   # the innermost first
        word = re.sub(r"\$\{[^{}]*\}", "$", word)
    return word


def _known(word, known):
    """WORD, or the path or tool name it stands for: a variable in KNOWN, a `$(… which X)`. One it cannot tell, or
    whose value is more than one word, stays as typed."""
    for _ in range(DEPTH):
        name, tool = VARIABLE.match(word), WHICH.match(word)
        value = tool.group(1) if tool else known.get(name.group(1) or name.group(2), "") if name else ""
        # a space inside a substitution of its own is no second word: `$(realpath x)/bin/hail`
        if not value or not tool and not WHICH.match(value) and re.search(r"\s", _plain(value)):
            break
        word = value
    return word


def _known_text(word, known):
    """What the variable WORD was set to in KNOWN, of any length; "" for any other word."""
    name = VARIABLE.match(word)
    return known.get(name.group(1) or name.group(2), "") if name else ""


def _tool_at(g, words, known=None):
    """The index in WORDS of the tool they run: past a shell or an interpreter to its script, and past `regatta`,
    which runs the tool named next. With KNOWN, each word on the way is first put as what it stands for, in place."""
    i = 0
    for _ in range(DEPTH):
        words[i] = _known(words[i], known) if known is not None else words[i]
        name, rest = os.path.basename(words[i]), words[i + 1:]
        if name == "regatta" and rest:
            i += 1
            continue
        how, at = _given(g, name, rest) if name in g.SHELL or g.INTERPRETER.match(name) else (None, None)
        if how != "script":
            break
        i += 1 + at
    return i


def commands(g, cmd, cwd, depth=0, known=None):
    """([(words, folder, assignments)], whether all of it was read) for every simple command `cmd` runs: the words
    from the command's own on, wrappers, keywords and redirections gone; the folder a `cd`, a subshell or `env -C`
    leaves it in. A shell's -c code, heredoc or here-string, an eval, a trap and a substitution are read as commands too.
    KNOWN is what the shell around it had set."""
    pre, known = _Text(cmd), dict(known or {})
    out, whole = [], pre.whole
    wall = g.Rules([], None, g.FENCE_CANDIDATE, g.FENCE_HARMLESS, fence=True)   # no folder: the readers' shape alone

    def said(word):   # the word as typed
        return HELD.sub(lambda m: pre.held[int(m.group(1))][1], word)

    def nest(code, at):
        nonlocal whole
        got, read = commands(g, code, at, depth + 1, known) if depth < DEPTH else ([], False)
        out.extend(got)
        whole = whole and read
    try:
        segs = list(segments_with_seps(pre.text, joined=True))
    except ValueError:
        return [], False
    shells, pushed, data, before = [], [], "", []
    for k, (seg, sep) in enumerate(segs):
        for ch in sep:   # a subshell's `cd` ends with it
            if ch == "(":
                shells.append(cwd)
            elif ch == ")" and shells:
                cwd = shells.pop()
        after = segs[k + 1][1] if k + 1 < len(segs) else ""
        # words the shell runs none of: an array's and a `[[ … ]]`'s, to its end; a function's name, a case pattern
        if data == ")" and ")" in sep:
            data = ""
        if sep.rstrip(";") == "(" and before and ARRAY.match(before[-1]):   # `(;`: its first word is on the next line
            data = ")"
        elif _own(g, seg)[:1] == ["[["]:
            data = "]]"
        # and a `case WORD in` whose pattern is on the next line, or is the first of several
        idle = (data or after.startswith("()") or seg[-1] == PATTERN
                or "case" in seg[:-1] and _own(g, seg)[1:2] == ["in"])
        if data == "]]" and "]]" in seg:
            data = ""
        before = seg
        fed = [seg[i + 1] for i, t in enumerate(seg[:-1]) if is_redirect(t) and t.endswith("<<")]   # `<<` and `<<<`
        for m in HELD.finditer(" ".join(seg)):
            code, source = pre.held[int(m.group(1))]
            if source:   # a substitution's; a heredoc body, held with no source, is code only for a shell (below)
                nest(code, cwd)
        if idle:
            continue
        plain = g._strip_redirects([t for i, t in enumerate(seg) if t != "<<<" and (i == 0 or seg[i - 1] != "<<<")])
        plain = _own(g, plain)
        front = next((i for i, w in enumerate(plain) if not (ASSIGN.match(w) or CHANGES.match(w))), len(plain))
        for w in filter(CHANGES.match, plain[:front]):   # what the variable holds then is not known
            known.pop(CHANGES.match(w).group(1), None)
        plain = [w for i, w in enumerate(plain) if i >= front or not CHANGES.match(w)]
        known.update({n: said(v) for n, v in _set_by(g, plain).items()})
        words, at = g._unwrap_cmd(plain, cwd, wall)[:2]
        if not words:
            continue
        run = [said(w) for w in words]
        i = _tool_at(g, run, known)
        if os.path.basename(run[i]) in TOOLS:   # an argument that may hold its sending flag
            whole = whole and not any(LIST.match(w) or SENDS & set(_known_text(w, known).split())
                                      or w.startswith("${") and SENDS & set(re.findall(r"--\w+", w)) for w in run[i + 1:])
        at = said(at) if at else at
        verb, rest = os.path.basename(run[0]), run[1:]
        moved, to = g._step_dir_cmd(verb, [w for w in rest if not w.startswith("-")], at, pushed, wall)
        if moved:
            cwd = to
            continue
        env = {n: said(v) for n, v in _assignments(plain, words[0]).items()}
        out.append((run, at, env))
        if verb == "eval":
            nest(" ".join(rest), at)
        elif verb == "trap":   # its code runs in this shell, later
            nest(next((w for w in rest if not w.startswith("-")), ""), at)
        elif verb in g.SHELL:
            how, i = _given(g, verb, rest)
            if how == "code" and i < len(rest):
                nest(rest[i], at)
            for word in fed if how == "stdin" else []:
                body = HELD.fullmatch(word)
                nest(said(word) or (pre.held[int(body.group(1))][0] if body else ""), at)
    return out, whole and data != "]]"   # a `[[` never seen to close hid all that followed


def tool_of(g, words):
    """(the word that names the tool the words run, its arguments)."""
    i = _tool_at(g, words)
    return words[i], words[i + 1:]


def judge(g, cmd, cwd, inner):
    """(kind, the listed tool, the refusal) for a Bash command of a session inside the scopes `inner`, [(name,
    folders)]: "out" with its refusal, "out?" with none for text that names a tool and could not be read whole, or
    (None, None, None)."""
    runs, whole = commands(g, cmd, cwd)
    for words, _, _ in runs:
        word, args = tool_of(g, words)
        tool = os.path.basename(word)
        what = TOOLS[tool](args) if tool in TOOLS else None
        if what:
            return "out", tool, REASON.format(what=what, scope=inner[0][0], owner=g.OWNER)
        whole = whole and "$" not in os.path.basename(_bare(word))   # a tool this reader cannot tell
    named = None if whole else NAMED.search(DEFAULT.sub(" ", cmd))
    return ("out?", named.group(1), None) if named else (None, None, None)
