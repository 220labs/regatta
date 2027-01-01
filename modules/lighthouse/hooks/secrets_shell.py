"""Pure shell parsing shared by secrets_guard; stdlib only, no filesystem reads."""
import os
import re
import shlex


# A heredoc's opener: `<<EOF`, `<<-EOF`, `<<'EOF'`, `<<"END-DOC"`, `<<\EOF`, `<<EOF.md`. Groups:
# 1 the dash, 2 a quote and 3 the quoted delimiter, 4 a backslash and 5 the bare one.
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(?:(['\"])([^'\"\s]+)\2|(\\?)([A-Za-z_][A-Za-z0-9_.-]*))")


# rtk (a token-filtering CLI) runs the command after it: `rtk grep -r` walks as grep does (2026-11-17).
WRAPPERS = {"sudo", "command", "env", "nohup", "time", "exec", "nice", "xargs", "rtk"}


class _Quoted(str):
    """A word token whose shell punctuation was quoted or escaped (`\\;`, `';'`, `\\(`, `'>'`…)."""


_QUOTED_PUNCT = "\x00"


def unquoted_newlines_to_semicolons(cmd):
    out, quote, esc = [], None, False
    for ch in cmd:
        if esc:
            esc = False
        elif ch == "\\" and quote != "'":
            esc = True
        elif quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "\n":
            ch = ";"
        out.append(ch)
    return "".join(out)


def _prep_shell(cmd):
    """Unquoted newlines → `;`, and quoted or escaped `;&|()<>` marked so shlex's stripped tokens
    keep `find … \\; -exec …`, `';'`, `\\( … \\)` and `'>'` inside the command (round 3 S3, 2026-11-07)."""
    out, quote, esc = [], None, False
    for ch in cmd.replace(_QUOTED_PUNCT, ""):
        if esc:
            esc = False
            out.append(ch + (_QUOTED_PUNCT if ch in ";&|()<>" else ""))
            continue
        if ch == "\\" and quote != "'":
            esc = True
            out.append(ch)
            continue
        if quote:
            if ch == quote:
                quote = None
                out.append(ch)
            else:
                out.append(ch + (_QUOTED_PUNCT if ch in ";&|()<>" else ""))
            continue
        if ch in "'\"":
            quote = ch
            out.append(ch)
            continue
        out.append(";" if ch == "\n" else ch)
    return "".join(out)


def segments_with_seps(cmd, joined=False):
    """[(simple command's words, the separator token before it — '' for the first)]; `joined`: every separator
    token since the last command as one text (`) && git` gives `)&&`), for a reader that follows subshells."""
    lex = shlex.shlex(_prep_shell(cmd), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    seg, sep = [], ""
    for tok in lex:
        clean = tok.replace(_QUOTED_PUNCT, "")
        # `<(` and `>(` open a process substitution: a command of its own (review S2e, 2026-10-16)
        if clean and _QUOTED_PUNCT not in tok and (
                set(clean) <= set(";&|()") or (clean.endswith("(") and set(clean) <= set("<>("))):
            if seg:
                yield seg, sep
            seg, sep = [], (sep + clean if joined and not seg else clean)
        else:
            seg.append(_Quoted(clean) if _QUOTED_PUNCT in tok and set(clean) <= set("<>&0123456789") else clean)
    if seg:
        yield seg, sep


def segments(cmd):
    for seg, _ in segments_with_seps(cmd):
        yield seg


def is_redirect(tok):
    return (not isinstance(tok, _Quoted) and bool(tok)
            and set(tok) <= set("<>&0123456789") and bool(set(tok) & set("<>")))


def blank_single_quoted(cmd):
    """cmd with each single-quoted span outside double quotes emptied and each `\\``, `\\$` dropped:
    what is left is where bash runs `$(…)` and backticks. A `'[^']*'` regex took the apostrophe
    in "the owner's `…`" for a quote and hid the backticks (review S2b, 2026-10-16)."""
    out, quote, i = [], None, 0
    while i < len(cmd):
        ch = cmd[i]
        if quote == "'":
            if ch == "'":
                quote = None
                out.append(ch)
            i += 1
            continue
        if ch == "\\":
            nxt = cmd[i + 1:i + 2]
            out.append("_" if nxt in ("`", "$") and nxt else ch + nxt)
            i += 2
            continue
        if quote == '"':
            if ch == '"':
                quote = None
        elif ch in "'\"":
            quote = ch
        out.append(ch)
        i += 1
    return "".join(out)


def split_heredocs(cmd):
    """The command without its heredoc bodies, and [(the line that opens one, its body, whether
    its delimiter is quoted)]: an unquoted one's body still runs `$(…)` and backticks."""
    lines, kept, bodies, i = cmd.split("\n"), [], [], 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        for m in HEREDOC.finditer(line):
            delim, body = m.group(3) or m.group(5), []
            while i < len(lines) and (lines[i].lstrip("\t") if m.group(1) else lines[i]) != delim:
                body.append(lines[i])
                i += 1
            i += 1
            bodies.append((line, "\n".join(body), bool(m.group(2) or m.group(4))))
    return "\n".join(kept), bodies


def verb_of(words):
    while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]) or words[0] in WRAPPERS):
        words = words[1:]
    return os.path.basename(words[0]) if words else ""


def _exec_harmless(rest, harmless):
    """A `find`'s -exec/-execdir/-ok/-okdir commands are each one whose verb is in `harmless` (none is too).
    Only a rule whose harmless verbs name `find` asks (the bulletin's): there a find that runs nothing, or
    runs a grep, is no run of its file, while `-exec python3 {}` is judged as the walk it is."""
    for i, w in enumerate(rest[:-1]):
        if w in ("-exec", "-execdir", "-ok", "-okdir") and os.path.basename(rest[i + 1]) not in harmless:
            return False
    return True


# xargs' short options, GNU's and BSD's together, read as getopt reads a word: left to right, and the first option
# that takes a value ends the word, its value the rest of the word or else the next word (`-0I{}`, `-rI{}`, `-Ipath`:
# the `a` in `path` is I's value, never `-a`; the narrow round's findings 1, 2 and 5, comms S5). GNU's `-e`, `-i`
# and `-l` take an optional value, attached only; `-i` alone is `-I {}`.
_XARGS_VALUE = frozenset("adEIJLnPRSs")


_XARGS_OPTIONAL = frozenset("eil")


_XARGS_LONG = ("arg-file", "delimiter", "eof", "exit", "interactive", "max-args", "max-chars", "max-lines",
               "max-procs", "no-run-if-empty", "null", "open-tty", "process-slot-var", "replace", "show-limits",
               "verbose", "version", "help")


_XARGS_LONG_VALUE = frozenset({"arg-file", "delimiter", "max-args", "max-chars", "max-procs", "process-slot-var"})


def _unwrap_xargs(words: list) -> tuple:
    """Strip `xargs` and its options, returning (remaining words, -a files, the replacement string or "").
    getopt takes a long option's unambiguous prefix (`--arg=F`); an ambiguous one is read as each name it could be."""
    words, arg_files, repl = words[1:], [], ""
    while words:
        w, take = words[0], 1
        if w == "--":
            words = words[1:]
            break
        if not w.startswith("-") or w == "-":
            break
        if w.startswith("--"):
            name, eq, val = w[2:].partition("=")
            names = [n for n in _XARGS_LONG if n.startswith(name)]
            if not eq and set(names) & _XARGS_LONG_VALUE and len(words) > 1:
                val, take = words[1], 2
            if "arg-file" in names and (eq or take == 2):
                arg_files.append(val)
            if "replace" in names:
                repl = val or "{}"
        else:
            for i, c in enumerate(w[1:], 1):
                if c in _XARGS_VALUE:
                    val = w[i + 1:]
                    if not val and len(words) > 1:
                        val, take = words[1], 2
                    if c == "a" and val:
                        arg_files.append(val)
                    elif c in "IJ" and val:
                        repl = val
                    break
                if c in _XARGS_OPTIONAL:
                    if c == "i":
                        repl = w[i + 1:] or "{}"
                    break
        words = words[take:]
    return words, arg_files, repl


_PRINTF_SPEC = re.compile(r"%(%|[-+ #0]*\d*(?:\.\d+)?[a-zA-Z])")


def _printf_words(vals: list) -> list:
    if not vals:
        return []
    fmt = vals[0].replace("\\n", "\n").replace("\\t", "\t").replace("\\0", "\n")
    if "%" not in fmt:
        return [tok for v in vals for tok in v.replace("\\n", "\n").replace("\\t", "\t").replace("\\0", "\n").split()]
    fargs = vals[1:]
    out, idx, specs = [], 0, 0
    while True:
        used = [False]

        def _sub(m: re.Match) -> str:
            nonlocal idx
            if m.group(1) == "%":
                return "%"
            used[0] = True
            val = fargs[idx] if idx < len(fargs) else ""
            idx += 1
            return val.replace("\\n", "\n").replace("\\t", "\t").replace("\\0", "\n") if m.group(1).endswith("b") else val

        out.append(_PRINTF_SPEC.sub(_sub, fmt))
        specs += 1
        if not used[0] or idx >= len(fargs) or specs > 2000:
            break
    return [tok for chunk in out for tok in chunk.split()]


def _filter_pos_args(rest: list, val_opts: set) -> tuple[list, list]:
    opts, pos, skip, stop = [], [], False, False
    for w in rest:
        if skip:
            skip = False
        elif stop:
            pos.append(w)
        elif w == "--":
            stop = True
        elif w in val_opts:
            opts.append(w)
            skip = True
        elif w.startswith("-") and w != "-":
            opts.append(w)
        else:
            pos.append(w)
    return opts, pos


# GNU sed's s///e flag and `e` command run a shell; BSD sed has neither. An s command's own text
# is set aside first, then /regex/ addresses, so `s/sessionpipe install/x/` is no `e`.
SED_S = re.compile(r"s([^\w\s\\])(?:\\.|(?!\1).)*\1(?:\\.|(?!\1).)*\1([A-Za-z0-9]*)", re.S)
SED_E = re.compile(r"(?:^|[;\n{}!0-9$,])\s*e(?:[\s;}]|$)")
# Interpreter options that take the next word as their value (python -W/-X, node -r/--require,
# ruby -I/-r), so that word is not taken for the script.
INTERP_VALUE_OPTS = {"-W", "-X", "-Q", "-r", "-I", "--require", "--import", "--loader", "--experimental-loader"}


def _strip_redirects(words):
    """words without redirections: `>`, `<<` and the word after them, `2` in front of `>&`. Only
    shlex's words: it splits every unquoted redirection off, so a word starting with `<` is text."""
    out, i = [], 0
    while i < len(words):
        w = words[i]
        if is_redirect(w):
            i += 1 if w == "<<<" else 2   # a here-string's word is fed to the command: kept
            continue
        if w.isdigit() and i + 1 < len(words) and is_redirect(words[i + 1]):
            i += 1
            continue
        out.append(w)
        i += 1
    return out


def _interp_args(rest):
    """An interpreter's arguments → (the index in rest of the script or module it runs, or None;
    whether it reads code from stdin: `-`, or neither a script nor -c / -e code)."""
    code, i = False, 0
    while i < len(rest):
        w = rest[i]
        if w == "-":
            return None, True
        if w in ("--", "-m"):
            return (i + 1 if i + 1 < len(rest) else None), False
        if re.match(r"^-[A-Za-z]*[ce]$", w) or w in ("--eval", "--print"):
            code, i = True, i + 2
            continue
        if w.startswith(("--eval=", "--print=")):
            code, i = True, i + 1
            continue
        if w in INTERP_VALUE_OPTS:
            i += 2
            continue
        if w.startswith("-"):
            i += 1
            continue
        return i, False
    return None, not code


def _sed_execs(rest):
    """sed's arguments use GNU's `e` command or `s///e` flag, or a script file nobody sees here."""
    for w in rest:
        if w == "-f" or w.startswith("--file") or re.match(r"^-[a-zA-Z]*f$", w):
            return True
        if w.startswith("--expression="):
            w = w.split("=", 1)[1]
        elif w.startswith("-"):
            continue
        if any("e" in m.group(2) for m in SED_S.finditer(w)):
            return True
        if SED_E.search(re.sub(r"/(?:\\.|[^/\\\n])*/", " ", SED_S.sub("s", w))):
            return True
    return False


def _find_depth(rest):
    """find's -maxdepth, or None."""
    for i, w in enumerate(rest[:-1]):
        if w == "-maxdepth" and rest[i + 1].isdigit():
            return int(rest[i + 1])
    return None
