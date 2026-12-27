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

`git push` (cr-s2-redo S11, S12) passes only as one standalone literal push to a named or default remote, or a direct
address, whose effective push addresses all belong to every enclosing confidential scope (by the registry's `github`
names, or for `origin` alone by proving the real Git common directory matches an unnamed member, still requiring a
valid HTTPS/SSH/scp network address). It is judged in the current checkout, or in the one its single literal selector
names: `cd ABS &&` or `GIT_DIR=PATH` in front, or `-C PATH` or `--git-dir PATH`. A direct address, typed or a default,
is judged after the login's `pushInsteadOf` and `insteadOf` rewrites. Inherited `GIT_DIR`/`GIT_COMMON_DIR`/
`GIT_WORK_TREE` (even empty) and NAS paths are refused.
Past the budget no Git runs: only selectorless empty/`origin` passes when cwd lies in every enclosing scope by text.

Inside is what secrets_guard's fences() decides, handed here as [(scope, its folders)]. The hook loads this file
inside fence(), only for such a session's Bash call that no inward rule refused: a copy that is missing, broken or
raises costs this rule alone. It never imports secrets_guard, whose second copy would forget that the budget ran
out: the hook hands its own names over as `g` (its Helpers), TEXT_ONLY among them. Past the budget the four
tools' rules stand, as they need the text alone; a push is judged as said above.

Accepted misses, none worth a rule until fence.log or a scan shows it: a script that posts by itself, `find -exec`,
code piped into a shell, a substitution in an unquoted heredoc that is data, an unusual spelling of a listed tool, a
wrapper the guard does not unwrap (`caffeinate`, `stdbuf`, `time -p`), a tool run on another host through `ssh`,
arguments that only xargs' input holds or that follow a `<(…)`, a variable set to a listed tool and then to something
else on a line that may not run (`[ -x "$H" ] || H=true`), in a subshell, a pipeline or a function, or by `for`,
`read` or `unset`: the last value set by `=` in the text stands, and may refuse as well as miss. For a push: Git
aliases, computed verbs, submodules pushed by config, `git subtree push`, one another verb runs (`submodule foreach`,
`rebase -x`), and one typed into a running Codex shell that a `cd` already moved. Accepted refusals of
nothing: `pbcopy` in a case pattern written `(pbcopy)` or anywhere but last among its alternatives (`pbcopy|x)`),
first in an extglob (`!(pbcopy)`), as a word after an unquoted `${x:+(…)}`, a listed tool's path right after a `<(…)`,
and one in a heredoc whose delimiter is not a plain name (`<<'END OF FILE'`). Text this reader cannot read whole,
whose command word is a `$…` it cannot tell, or that hands a listed tool a list (`"$@"`, `"${a[@]}"`), a variable
set to its sending flag or that flag in a `${x:+…}`, passes, and is counted (`out?`) where it names a listed tool.
"""
import contextlib
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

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
GIT_VALUES = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                        "--super-prefix", "--attr-source", "--shallow-file"})
INHERITED_GIT = ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE")
PUSH_BOOL_FLAGS = frozenset({"-u", "--set-upstream", "-q", "--quiet", "-n", "--dry-run", "--force-with-lease"})
LEASE_RE = re.compile(r"^--force-with-lease=[A-Za-z0-9_./@+%][A-Za-z0-9_./@+%-]*:[A-Za-z0-9_./@+%=-]*$")
PUSH_LINE_RE = re.compile(r"^[A-Za-z0-9_./:@+%=\-'\" \t&]+$")   # `&` for the one `cd ABS &&`: no word takes it
PUSH_UNQUOTED = re.compile(r"^[A-Za-z0-9_./:@+%=-]+$")
PUSH_QUOTED = re.compile(r"""^(?:'([A-Za-z0-9_./:@+%=\- ]+)'|"([A-Za-z0-9_./:@+%=\- ]+)")$""")
REMOTE_NAME = re.compile(r"^[A-Za-z0-9._@-]+$")
PUSH_ROUTES = re.compile(r"^(remote\.pushdefault|branch\..*\.(pushremote|remote))$", re.S)
REWRITES = re.compile(r"^url\..*\.(push)?insteadof$", re.S)
# in text, to count a miss; the options are bounded, or a run of `git -x git -x` costs a rescan at every `git`
PUSHES = re.compile(r"(?<![\w.-])git\s+(?:-\S+\s+(?:[^\s-]\S*\s+)?){0,16}push(?![\w.-])")
# of the budget: what the probes may take, and the point in the hook's own run they end by, so a stalled one refuses
# before the hook gives up and reads the text alone
PROBE_SHARE, PROBE_END = 0.6, 0.9
NET_URL = re.compile(r"^(https|ssh|git\+ssh|ssh\+git)://(?:[^@/?#\s\\]*@)?([A-Za-z0-9][A-Za-z0-9._-]*)(?::(\d+))?/([^\s?#\\]+)$", re.I)
SCP_URL = re.compile(r"^(?:[^@/:?#\s\\]+@)?([A-Za-z0-9][A-Za-z0-9._-]*):/?([^/:?#\s\\][^:?#\s\\]*)$")
GITHUB = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)*github\.com\.?$", re.I)
GH_SEG = re.compile(r"^[a-z0-9._-]*[a-z0-9_-][a-z0-9._-]*$")

REASON = ("⛔ `{what}`: this session is inside confidential scope `{scope}`, and that would send its text outside. "
          "Nothing was sent. To hand work out, write a brief and run `pickup seed --from {scope} --repo <open repo> "
          "--file <brief> <topic>`; it is reviewed on the way. Do not retry it another way; if it must go out as it "
          "is, leave it for {owner}.")
PUSH_FOREIGN = ("⛔ `git push` to {where}: this session is inside confidential scope `{scope}`, and that would send "
                "its text outside. Nothing was sent. To hand work out, write a brief and run `pickup seed --from "
                "{scope} --repo <open repo> --file <brief> <topic>`; it is reviewed on the way. Do not retry it "
                "another way; if it must go out as it is, leave it for {owner}.")
UNREADABLE = "could not read repository or remote; if git was only slow, try once more"
PUSH_FORM = ("⛔ `git push` ({why}): this session is inside confidential scope `{scope}`. Nothing was sent. For an "
             "owned destination, run the push by itself: `git push -u origin claude/<branch>`, or for another checkout "
             "`git -C <absolute-path> push -u origin claude/<branch>`. Type the folder out, not in a variable, for any "
             "other git command too. "
             "For another repo, write a brief and run `pickup seed --from {scope} --repo <open repo> --file <brief> "
             "<topic>`; leave anything else for {owner}.")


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


def _unread(word):
    return "$" in word or "`" in word


def _push_candidate(args):
    """Rule 1: literal `push` after global options, or any remaining `push` when an empty word, expansion or
    substitution makes the prefix uncertain. Exact `-h`/`--help` alone after an unambiguous push is exempt."""
    i = 0
    while i < len(args):
        w = args[i]
        if not w or _unread(w):
            return "push" in args[i + 1:]
        if w in GIT_VALUES:
            if i + 1 >= len(args):
                return False
            if not args[i + 1] or _unread(args[i + 1]):
                return "push" in args[i + 2:]
            i += 2
        elif w.startswith("-"):
            i += 1
        else:
            return w == "push" and args[i + 1:] not in (["-h"], ["--help"])
    return False


def _tokenize_push(line):
    """Split a pre-validated single line on spaces/tabs, keeping quoted segments intact; None on unclosed quote."""
    tokens, i, n = [], 0, len(line)
    while i < n:
        while i < n and line[i] in (" ", "\t"):
            i += 1
        if i >= n:
            break
        start, q = i, ""
        while i < n and (q or line[i] not in (" ", "\t")):
            q = "" if q and line[i] == q else line[i] if not q and line[i] in ("'", '"') else q
            i += 1
        if q:
            return None
        tokens.append(line[start:i])
    return tokens


def _operand(tok, allow_quoted=False):
    m = PUSH_QUOTED.match(tok) if allow_quoted else None
    val = tok if PUSH_UNQUOTED.match(tok) else (m.group(1) or m.group(2)) if m else None
    return None if not val or val.startswith("-") else val


def _selector(tokens):
    """(the one literal selector in front of `push`, ("cd"|"folder"|"git_dir", its path) or None; the index past `push`), or
    None for words that are not `[cd ABS && | GIT_DIR=PATH] git [-C PATH | --git-dir PATH | --git-dir=PATH] push`."""
    found, i = [], 0
    if tokens[0] == "cd" and tokens[2:3] == ["&&"]:
        path = _operand(tokens[1], allow_quoted=True) or ""
        if not os.path.isabs(path) or ".." in path.split("/"):   # the shell folds a `..` by the text, git by the disk
            return None
        found, i = [("cd", path)], 3
    elif tokens[0].startswith("GIT_DIR="):
        found, i = [("git_dir", _operand(tokens[0][8:], allow_quoted=True))], 1
    if tokens[i:i + 1] != ["git"]:
        return None
    word, value, i = "".join(tokens[i + 1:i + 2]), "".join(tokens[i + 2:i + 3]), i + 1
    if word in ("-C", "--git-dir"):
        found.append(("folder" if word == "-C" else "git_dir", _operand(value, allow_quoted=True)))
        i += 2
    elif word.startswith("--git-dir="):
        found.append(("git_dir", _operand(word[10:], allow_quoted=True)))
        i += 1
    if tokens[i:i + 1] != ["push"] or len(found) > 1 or any(path is None for _, path in found):
        return None
    return (found[0] if found else None), i + 1


def _parse_push(cmd):
    """Parse one standalone literal push (rules 2-3) -> (target, refs, its _selector or None)|None."""
    line = cmd[:-1] if cmd.endswith("\n") else cmd
    if "\n" in line or "\r" in line:
        return None
    line = line.strip(" \t")
    tokens = _tokenize_push(line) if line and PUSH_LINE_RE.match(line) else None
    at = _selector(tokens) if tokens else None
    if at is None:
        return None
    (selector, i), repo, has_repo = at, "", False
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--":
            i += 1
            break
        if tok in PUSH_BOOL_FLAGS or LEASE_RE.match(tok):
            i += 1
        elif tok == "--repo" or tok.startswith("--repo="):
            raw = tok[7:] if "=" in tok else (tokens[i + 1] if i + 1 < len(tokens) else "")
            val = None if has_repo else _operand(raw, allow_quoted=True)
            if val is None:
                return None
            repo, has_repo, i = val, True, i + (1 if "=" in tok else 2)
        elif tok.startswith("-") or not (PUSH_UNQUOTED.match(tok) or PUSH_QUOTED.match(tok)):
            return None
        else:
            break
    pos = tokens[i:]
    if has_repo:
        return (repo, [], selector) if not pos else None
    if not pos:
        return "", [], selector
    target, refs = _operand(pos[0], allow_quoted=True), [_operand(r) for r in pos[1:]]
    return None if target is None or any(r is None for r in refs) else (target, refs, selector)


def _safe_path(g, p):
    # as typed or not at all: beside a core with no `land`, `passed` is always False, and only the text tells
    return p if p and os.path.isabs(p) and g.look_form(p) == p else None


def _git(g, folder, git_dir, *args, up=True, deadline=None, status=False, pwd=None):
    """Read-only git probe (hooks/fsmonitor off, login GIT_CONFIG_* restored, GIT_CONFIG omitted). PWD is what a `cd`
    left there: git tries an `includeIf "gitdir:…"` on that spelling of the folder too, and on none for `-C`. A relative
    GIT_DIR goes to git as typed for the same reason: made absolute, git would not try the shell's own PWD."""
    if g.TEXT_ONLY or not _safe_path(g, folder) or (
            git_dir is not None and not _safe_path(g, os.path.join(folder, git_dir))):
        return None
    left = (deadline - time.monotonic()) if deadline is not None else g.budget()
    if left <= 0:
        return None
    env = g._git_clean_env(folder, ceiling=not up)
    env.update({k: v for k, v in os.environ.items() if k.startswith("GIT_CONFIG_")})
    if pwd is not None:
        env["PWD"] = pwd
    cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-C", folder,
           *(["--git-dir", git_dir] if git_dir is not None else []), *args]
    try:
        got = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    except (OSError, ValueError):
        return None
    try:
        out = got.communicate(timeout=left)[0]
    except (OSError, ValueError, subprocess.SubprocessError):
        with contextlib.suppress(OSError):
            got.kill()   # never waited for, as subprocess.run would: one asleep in the kernel dies only once its call returns
        if getattr(got, "stdout", None) is not None:
            with contextlib.suppress(OSError):
                got.stdout.close()
        return None
    text = os.fsdecode(out)
    return (got.returncode, text) if status else (text if got.returncode == 0 else None)


def _common_dir(g, folder, git_dir, up=True, deadline=None, pwd=None):
    raw = _git(g, folder, git_dir, "rev-parse", "--git-common-dir", up=up, deadline=deadline, pwd=pwd)
    path = (raw[:-1] if raw.endswith("\n") else raw) if raw is not None else ""
    if not path or any(c in path for c in "\n\r\0"):
        return None
    full = path if os.path.isabs(path) else os.path.join(folder, path)
    return g.real(full) if _safe_path(g, full) else None


def _config(g, folder, git_dir, deadline=None, pwd=None):
    text = _git(g, folder, git_dir, "config", "-z", "--list", deadline=deadline, pwd=pwd)
    return None if text is None else [
        (k, v if sep else "") for rec in text.split("\0") if rec for k, sep, v in (rec.partition("\n"),)]


def _remote_name_ok(name):
    return bool(name and REMOTE_NAME.match(name) and not name.startswith("-") and name not in (".", ".."))


def _default_remote(g, folder, git_dir, rows, deadline=None, pwd=None):
    """Selected default remote (rule 5), or None on failed HEAD read, empty selection or `.`."""
    res = _git(g, folder, git_dir, "symbolic-ref", "-q", "HEAD", deadline=deadline, status=True, pwd=pwd)
    if res is None:
        return None
    rc, out = res
    if rc == 0:
        head = out[:-1] if out.endswith("\n") else out
        branch = head[len("refs/heads/"):] if head.startswith("refs/heads/") else ""
        if not branch or "\n" in branch or "\r" in branch:
            return None
    elif rc == 1 and out == "":
        branch = None   # detached HEAD: skip both branch keys
    else:
        return None
    routes = {k: v for k, v in rows if PUSH_ROUTES.match(k)}   # last setting wins, preserving case
    keys = (["branch.%s.pushremote" % branch, "remote.pushdefault", "branch.%s.remote" % branch]
            if branch is not None else ["remote.pushdefault"])
    target = next((routes[k] for k in keys if k in routes), None)
    if target is None:   # git's own fallback is a sole remote by any name, and get-url also reads a legacy .git/remotes/origin
        return "origin" if any(k in ("remote.origin.url", "remote.origin.pushurl") for k, _ in rows) else None
    return None if not target or target == "." else target


def _torn(rows, keys=()):
    """Whether a rewrite rule, or a setting among KEYS, holds a line break: git's answers are read line by line."""
    return any((k in keys or REWRITES.match(k)) and any(c in k + v for c in "\n\r") for k, v in rows)


def _rewritten(rows, word):
    """The address git pushes to for WORD typed as one (rule 6): the longest matching `pushInsteadOf`, else the longest
    `insteadOf`, put in once. None where two rules of that length name different bases: git takes the first it read."""
    for name in (".pushinsteadof", ".insteadof"):
        found = [(len(v), k[len("url."):-len(name)]) for k, v in rows
                 if k.startswith("url.") and k.endswith(name) and word.startswith(v)]
        if found:
            size = max(n for n, _ in found)
            bases = {base for n, base in found if n == size}
            return bases.pop() + word[size:] if len(bases) == 1 else None
    return word


def _direct(home, rows, word):
    """[the effective push address] of WORD, no plain remote name, or None where it is a configured remote's name too
    (git would take that remote's settings), a rewrite rule is torn or two conflict. HOME is the common git dir: git
    also reads a legacy `remotes/<name>` or `branches/<name>` file there, for a name with no slash."""
    if "/" not in word and any(os.path.lexists(os.path.join(home, old, word)) for old in ("remotes", "branches")):
        return None
    if _torn(rows) or any(k.startswith("remote.") and k[len("remote."):].rpartition(".")[0] == word for k, _ in rows):
        return None
    url = _rewritten(rows, word)
    return None if url is None else [url]


def _addresses(g, folder, git_dir, remote, rows, deadline=None, pwd=None):
    """Effective push URLs for configured REMOTE (rule 6), checking NUL config for embedded line breaks first. None for
    a remote with a `vcs` key, even empty: git hands it to a `git-remote-<vcs>` helper, which get-url does not show."""
    if any(k == "remote.%s.vcs" % remote for k, _ in rows):
        return None
    if _torn(rows, ("remote.%s.url" % remote, "remote.%s.pushurl" % remote)):
        return None
    raw = _git(g, folder, git_dir, "remote", "get-url", "--push", "--all", "--", remote, deadline=deadline, pwd=pwd)
    if not raw or not raw.endswith("\n") or "\r" in raw or "\0" in raw:
        return None
    urls = raw[:-1].split("\n")
    return urls if urls and all(urls) else None


def _network_url(url):
    """(scheme, host, path) for a valid HTTPS, SSH or scp-style network address without dot segments, else None."""
    if not url or any(ord(c) < 32 or ord(c) == 127 for c in url):
        return None
    if "://" in url:
        m = NET_URL.match(url)
        if not m or (m.group(3) is not None and not (1 <= int(m.group(3)) <= 65535)):
            return None
        scheme, host, path = m.group(1).lower(), m.group(2), m.group(4)
        if scheme != "https" and any(c in url[:m.start(2)] for c in "%["):   # git decodes an ssh URL, then finds its host
            return None
    else:
        m = SCP_URL.match(url)
        if not m:
            return None
        scheme, host, path = "ssh", m.group(1), m.group(2)
    p = path[:-1] if path.endswith("/") else path
    if not host.isascii():   # re.I folds a dotless i or a long s into the ASCII letter; git takes another domain
        return None
    return None if not p or any(s in ("", ".", "..") for s in p.split("/")) else (scheme, host, p)


def _github(url):
    """Lowercase `owner/name` on GitHub (or dotless SSH alias), else None."""
    parsed = _network_url(url)
    if parsed is None:
        return None
    scheme, host, p = parsed
    if not (GITHUB.match(host) or ("ssh" in scheme.split("+") and "." not in host)):
        return None
    low = p.lower()[:-4] if p.lower().endswith(".git") else p.lower()
    parts = low.split("/")
    return "/".join(parts) if len(parts) == 2 and all(GH_SEG.match(x) for x in parts) else None


def _owns(g, scope, url, home, repos, scopes, projects, common_cache, deadline=None):
    """Whether SCOPE owns push address URL (rule 7)."""
    if _network_url(url) is None:
        return False
    repo = _github(url)
    unnamed = []
    for key in g._members(scopes.get(scope), repos):
        if key not in repos:
            continue
        name = (repos[key] if isinstance(repos[key], dict) else {}).get("github")
        if name:
            if repo and str(name).strip().lower() == repo:
                return True
        elif home is not None:
            unnamed.append(key)
    for key in unnamed:
        if key not in common_cache:
            common_cache[key] = _common_dir(g, str(projects / key), None, up=False, deadline=deadline)
        if common_cache[key] == home:
            return True
    return False


def _check_push(g, cmd, cwd, inner, whole, candidates):
    """Judge recognized push candidate(s) (rules 2-7) -> (reason, scope) or (None, None)."""
    first = inner[0][0]

    def form(why, sc=first):
        return PUSH_FORM.format(why=why, scope=sc, owner=g.OWNER), sc

    parsed = _parse_push(cmd) if whole and len(candidates) == 1 else None
    if parsed is None:
        return form("unsupported form")
    if any(k in os.environ for k in INHERITED_GIT):
        return form("inherited Git directory override: unset it")
    target, _, selector = parsed
    if g.TEXT_ONLY:
        away = next((s for s, dirs in inner if not g._within(cwd, dirs)), None)
        plain = target in ("", "origin") and selector is None
        return (None, None) if plain and not away else form("past the hook budget; try once more", away or first)
    folder, git_dir, pwd = cwd, None, None
    if selector:   # joined, never folded: git follows a link before its `..`
        path = os.path.join(cwd, selector[1])
        folder, git_dir = (cwd, selector[1]) if selector[0] == "git_dir" else (path, None)
        pwd = os.path.normpath(path) if selector[0] == "cd" else None   # as the shell tidies it; it holds no `..`
    b = g.budget()
    deadline = time.monotonic() + b * PROBE_SHARE
    if g.STARTED is not None:   # None: imported, with no parent counting
        deadline = min(deadline, g.STARTED + b * PROBE_END)
    home = _common_dir(g, folder, git_dir, up=True, deadline=deadline, pwd=pwd)
    rows = _config(g, folder, git_dir, deadline=deadline, pwd=pwd) if home is not None else None
    if rows is None:
        return form(UNREADABLE)
    if not target:
        target = _default_remote(g, folder, git_dir, rows, deadline=deadline, pwd=pwd)
        if target is None:
            return form(UNREADABLE)
    named = _remote_name_ok(target)
    urls = (_addresses(g, folder, git_dir, target, rows, deadline=deadline, pwd=pwd) if named
            else _direct(home, rows, target))
    if not urls:
        return form(UNREADABLE if named else "a direct address that is a configured remote's name too, or whose "
                    "rewrite rules do not read or conflict: use a plain remote name")
    repos, scopes = g._registry()
    projects, common_cache = g._path_key("projects", Path.home() / "projects"), {}
    origin_home = home if target == "origin" else None
    for scope, _ in inner:
        if not all(_owns(g, scope, u, origin_home, repos, scopes, projects, common_cache, deadline) for u in urls):
            if origin_home is not None and time.monotonic() >= deadline and any(
                    common_cache.get(k, "") is None for k in g._members(scopes.get(scope), repos)):
                return form(UNREADABLE, scope)
            return PUSH_FOREIGN.format(where="`%s`" % target if named else "a direct address", scope=scope, owner=g.OWNER), scope
    return None, None


def judge(g, cmd, cwd, inner):
    """(kind, the listed tool, the refusal, the scope) for a Bash command of a session inside the scopes `inner`,
    [(name, folders)]: "out" with its refusal, "out?" with none for text that names a tool and could not be read
    whole, or None four times."""
    runs, whole = commands(g, cmd, cwd)
    candidates = []
    for words, _, _ in runs:
        word, args = tool_of(g, words)
        tool = os.path.basename(word)
        what = TOOLS[tool](args) if tool in TOOLS else None
        if what:
            return "out", tool, REASON.format(what=what, scope=inner[0][0], owner=g.OWNER), inner[0][0]
        if tool == "git" and _push_candidate(args):
            candidates.append(args)
        whole = whole and "$" not in os.path.basename(_bare(word))   # a tool this reader cannot tell
    if candidates:
        try:
            why, scope = _check_push(g, cmd, cwd, inner, whole, candidates)
        except Exception:   # cq: broad-except a parse or probe error must deny, never fail open past judge()
            why, scope = PUSH_FORM.format(why=UNREADABLE, scope=inner[0][0], owner=g.OWNER), inner[0][0]
        if why:
            return "out", "git push", why, scope
        return None, None, None, None
    named = None if whole else NAMED.search(DEFAULT.sub(" ", cmd))
    if named:
        return "out?", named.group(1), None, inner[0][0]
    if not whole and PUSHES.search(cmd):
        return "out?", "git push", None, inner[0][0]
    return None, None, None, None
