"""A small reader of shell text for the checkpoint hook: pure text in, plain data out, no disk, no git.

  over_bound(command)    the first size of `command` that is over the hook's bound, or None (BOUND, below).
  offers(command, cwd)   each command of `command` for the hook to judge beside its own reading: its wrappers off, with the
                         folder a `cd` left it in. Raises as scan does.
  scan(command)   the commands a shell would run for `command`, for the closed grammar below. Raises Unmodelled for
                  anything else, and the caller then keeps the verdict it already has.

The grammar: words with quotes, `$'…'`, `$"…"`, `$x` and `${…}`; the operators `;` `&` `&&` `||` `|` `|&` and a line
end; redirects and here-strings; `( … )`; the substitutions `$(…)`, a backtick pair, `<(…)` and `>(…)`, each with the
commands inside read by this same grammar, and `$((…))` of plain names and numbers; the keywords if, then, elif, else, fi,
while, until, for, do, done, `{`, `}`, `!`, time; `[[ … ]]`; comments.
Outside it, so Unmodelled: any other `$((…))`, `${ x; }`, a `<(…)` inside a `${…}`, zsh's `=(…)`, a comment inside a `$(…)`
that holds a quote or a bracket or ends in a backslash (bash 3.2 reads on past it), a backslash in a backtick pair inside a
`${…}` but one before a backslash, a backtick, a `$` or a line end, one right behind a redirect's sign in any such pair, a bare `}` or
a `$'…'` in a `$(…)` inside a `${…}`, a brace list that holds a quote, a range from a small letter to a capital one or back, or a `$` at
an item's end, in a word with a `"$(…)"`, one that holds a blank, an operator, such a `$` or a `#` at an item's start in a word with a
`<(…)`, four backslashes right behind a `$(` in a backtick pair, inside a substitution `"$$(`, `"$$[`, `$$"…"`, a `#` behind an escaped
blank, and in an unquoted `${…}` there a `)` or a `#` behind a blank, a here-document, `case`, a function, an array, a subscript that is not plain, `((…))`, `select`, `coproc`, zsh's
`foreach`, `repeat` and `nocorrect`, an assignment that sets what a name
runs (`functions[ls]=…`, `BASH_CMDS[ls]=…`) or switches one of zsh's options (`options[…]=…`), any mention of such a table
where the shell evaluates text once more, a read too (`${commands[git]}`, `[[ -n ${options[k]} ]]`), a glob group, an escape
in `$'…'` other than `\\n`, `\\t`, `\\\\` or a quote, a continued line inside a word or an operator, zsh's `>!`, a quote, a
group or a substitution that never closes, groups nested past MAX_DEPTH in one list of commands, `${…}` and substitutions
nested past it, more than MAX_CMDS commands, groups and substitutions (a keyword alone on its line or before a `(` counts
too), more than MAX_CHARS characters.

A rarer spelling of a form it reads raises too, where reading on could go wrong: a brace list as the program, `{fd}> f` or
`10> f`, zsh's `${(f)x}`, a `]]` with no blank before it, a quoted substitution the shell may run all the same, a
quote or a backslash in the name after a `>&` (bash up to 5.2 takes them off twice). So does a form bash and zsh read apart, since
either may run the text: `{x y}` and `{ x y}` (zsh's groups), `1=2 x`, `é=2 x`, `=x y` and `$u=x y` (zsh runs x),
`x=1 if y`, `x=1 time if y`, `a | time [[ … ]]`, `x {fd} >f`, `$$'x'`, `x$~`, `$^x`, `STTY=x y`, `fi then` (a keyword but a closer straight after `fi` or `done`), `2&>f`, `>&2-`, `x &!y`, `<1-9>`, `[[(x)`, a `(` or a `{`
in an unquoted `${…}`, `$x[…]` where its subscript is not plain, `!(x)` and any other keyword but `{` with a `(` glued to it, a `(`,
a `[[` or a group's keyword after `time -p`, `time --` or a `time` inside what another one measures (`time time`, `time { time`), or
after a `time` right behind `if`, `elif`, `while`, `until` or `!` (a program to bash 3.2). An option but `-p` and `--` after any `time`
that is the keyword raises too (`time -o f x`: bash's posix mode and dash run x). `$"…"` is read as bash's plain quote all the same (zsh keeps the `$`:
`> $"f"` writes `$f` there); both end it at the same place. A glob and a `~` stay as typed, and so do a brace list (bar a range
between a capital and a small letter, either way, `{A..z}`) and zsh's `=x` in an argument or as a redirect's file (`a > =x`: zsh
writes the file of the program x). A redirect with no command is a command with no words: zsh runs `cat` or its pager there.

A substitution's output is not followed: its word holds a bare `$()` there, as the hook's own reading has it.
A variable stays as typed and its value is not followed: a substitution in the value given to a variable that `typeset -i`,
or in zsh any arithmetic (`$w[m=1]`, `[[ m=1 -eq 1 ]]`), made a number elsewhere is read as text, and so is one given to a
variable the shell runs by itself later (`PS4` under `set -x`, `BASH_ENV`; zsh's `NULLCMD` names a program) and one in the
name of a file that a glob finds (`>& *.log`, where bash up to 5.2 expands the name once more), and one in a value read again where it
stands: `[[ $x -eq 1 ]]`, `${n:x}`, `m[$x]=1`, `${!x}`, `>& $x`.
So is the name of a table that a value holds, whole or in part, the shell's own values too: `x=BASH_CMDS; [[ $x[ls]=5 -eq 5 ]]`,
`x=bash_cmds; [[ ${x^^}[ls]=5 -eq 5 ]]`, `${x}_CMDS`, `${-:1:1}ASH_CMDS`. Only letters typed where the text is evaluated count.
What a builtin does with its arguments (`let`, `test -v`, `export OPTIND=…`) is the caller's to judge: they come as words. So
nothing follows one that changes how later lines are read: an alias, `export hist''chars=…`, `setopt rcquotes`, `disable -r '[['`, `set -o history -H`.
Nor does it follow an assignment that moves bash to a character set other than UTF-8 (`LC_ALL=zh_TW.BIG5`, where a backslash may
be half of a character of a later line).
Nor does it follow a script on zsh's standard input past a line zsh refuses (`! ! a`): zsh goes on with the next, inside a quote too.

It never says a command is safe: it reads what is there, and the hook's own check judges it
(docs/hook-guard-gaps-redo-2026-12-24.md: the reader S1, the bound and the offers S2, the substitutions S3, with the limits by number).
"""
import os
import re
from bisect import bisect_left
from collections import namedtuple

MAX_CHARS, MAX_DEPTH, MAX_CMDS = 100_000, 6, 400

GROUPS = {"if": "fi", "while": "done", "until": "done", "for": "done", "{": "}"}   # each opener, and what closes it
CLOSERS = {"fi", "done", "}", ")"}
KEYWORDS = {*GROUPS, "fi", "done", "}", "then", "else", "elif", "do", "!", "time"}
TIME_OPTIONS = ((["time"], "-p"), (["time"], "--"), (["-p"], "--"))   # the keyword, and what it takes, once each
# `in`: a `for` header over two lines; the last three are zsh's own, and to bash a program each
UNMODELLED_HEADS = {"case", "esac", "function", "select", "coproc", "in", "foreach", "nocorrect", "repeat"}
# after `x=1`, and after the `time` or `!` behind it or behind a `|`: a program's name or argument to bash, the keyword to zsh
ZSH_KEYWORDS = (KEYWORDS - {"!", "time", "{", "}"}) | UNMODELLED_HEADS | {"[["}

PLAIN_RE = re.compile(r"[^ \t\n;&|()<>\\'\"$`]+")   # a carriage return is a word's character, as to the shell
DQ_PLAIN_RE = re.compile(r'[^"\\$`]+')
BRACE_PLAIN_RE = re.compile(r"[^({}\\'\"$`<>\n]+")
REDIR_RE = re.compile(r"([0-9]*)(>>|>\||>&|<<<|<<|<&|<>|>|<)|(&>>|&>)")
NUMERIC_GLOB_RE = re.compile(r"<[0-9]*-[0-9]*>")
# a name's character is written as "none of ASCII's others": the same set as [\w\x80-\U0010ffff], which takes 8 ms to compile each time
FD_NAME_RE = re.compile(r"\{[^\x00-/:-@\[-^`{-\x7f]+(?:\[.*)?\}", re.S)   # whatever the brackets hold: bash evaluates `{m[']$(x)']}>f`
PROCESS_RE = re.compile(r"[0-9]*[<>]\(")   # `2>(x)` is one word: a `2` with a substitution behind it
BACKTICK_RE = re.compile(r"`((?:[^`\\]|\\.)*)`", re.S)
# numbers, plain names and brackets two deep, to the `))`: `$((a) | (b))` is a substitution that starts with a group
_SUM = r"(?:[^()<>'\"\\`$\n;#{}\[\]]|[<>](?!\()|(?<=[\w$])#|\$(?=[\w#?])|\$\{#?\w+\}%s)*"
SUM_RE = re.compile(r"\$\(\((" + _SUM % (r"|\(" + _SUM % (r"|\(" + _SUM % "" + r"\)") + r"\)") + r")\)\)")
READ_RE = re.compile("\0\1*")   # a substitution that is read, as Scan.hold leaves it in the text
ANSI_RE = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
ANSI_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", "'": "'", '"': '"'}
# an assignment to zsh and a program to bash: `1=x`, and a name with a letter past ASCII. zsh takes marks and digits there that
# `\w` leaves out, so here and below any character past ASCII counts as a name's
ZSH_ASSIGN_RE = re.compile(r"(?:[0-9]+|[^\x00-@\[-^`{-\x7f][^\x00-/:-@\[-^`{-\x7f]*(?:\[[^\]]*\])?)\+?=")
# a program after a `=`, which zsh runs. What may leave nothing hides it (`''=x`, `$u=x`, `"${u%y}"=x`), and a `${…}` may hold it
# (`${u:-=x}`): so a first word that starts with an expansion raises on any `=`, a quoted one too, but the own one of a
# `${u:=y}` or a `$=u` it starts with
NO_QUOTES_RE = re.compile(r"""\\\n|\$?"|\$?''""")
OWN_EQUALS_RE = re.compile(r'"?\$(?:\{\w+:?=|=(?=\w))')
# what a name runs, set by an assignment: `functions[ls]='…'` in zsh, `BASH_CMDS[ls]=…` in bash, and `${functions[ls]::=…}`; and
# zsh's `options[braceccl]=on`, after which `s{u}do x` runs sudo
TABLE_RE = re.compile(r"(?<![^\x00-/:-@\[-^`{-\x7f])(?:(?:(?:dis_)?(?:functions|[gs]?aliases)|commands|options)\[|(?:BASH_CMDS|BASH_ALIASES)(?![^\x00-/:-@\[-^`{-\x7f]))")
# the only braces read in a number's `for` list, `{1..3}` and `{80,120}` and a plain `${n}`: another may make a `$` (`{'#'..'%'}`)
NUMBER_LIST_RE = re.compile(r"\{[0-9.,-]+\}|\$\{\w+(?:\[[@*\w]\])?\}")
NAME_RE = re.compile(r"[A-Za-z_]\w*", re.A)
PARAM_RE = re.compile(r"[A-Za-z_]\w*|[0-9@*#?$!-]", re.A)
ASSIGN_RE = re.compile(r"([A-Za-z_]\w*)(?:\[[^\]]*\])?\+?=", re.A)
# the shells' own numbers: zsh's `typeset -i`, bash's `declare -i`, and what they leave out (found by giving names a value,
# with a job after it for the REPORT ones, and in bash 5's source). A value given to one is evaluated, so a quoted substitution
# in it may run
INTEGERS = {"OPTIND", "HISTCMD", "RANDOM", "SECONDS", "COLUMNS", "LINES", "HISTSIZE", "SAVEHIST", "FUNCNEST", "KEYTIMEOUT", "LISTMAX",
            "MAILCHECK", "LOGCHECK", "TMOUT", "DIRSTACKSIZE", "TTYIDLE", "SHLVL", "PPID", "UID", "EUID", "GID", "EGID",
            "ERRNO", "TRY_BLOCK_ERROR", "TRY_BLOCK_INTERRUPT", "LINENO", "BASHPID", "SRANDOM", "ARGC", "status", "ZSH_SUBSHELL",
            "ZLE_RPROMPT_INDENT", "REPORTTIME", "REPORTMEMORY", "MBEGIN", "MEND"}
# where a command may start the shell reads `m[` to its `]` as one word, blanks and `#` too: only a plain one is read here
# (a `${…}` in it closes before the `]`: in `m[${x:-]}]=1 y` the first `]` ends nothing; one that holds another `${` is not read)
SUBSCRIPT_RE = re.compile(r"[^\x00-@\[-^`{-\x7f][^\x00-/:-@\[-^`{-\x7f]*\[((?:[^][\s;&|()<>#'\"\\`${}]|\$\{[^][\s;&|()<>#'\"\\`{}]*\}|\$(?!\{))*\])?")

# `${m[…]}`: to the shell a `}` or a quoted `]` in the subscript closes nothing, so only a subscript with neither is read
# (zsh takes one after `${@`, `${#` and an inner `${…}` too, and a second one after the first, and bash 5.2 one in `${x@Q[` and
# behind what is no operator after the name, `${!x${*}[`, `${!x]${*}[`, `${!x[1]!${*}[`: these are never read, so an `@` is read
# only with its one letter and the `}`, and a `*` only before the `}`)
INDEXED_RE = re.compile(r"\$\{[!#]?(?!\$\{)(?:[^\x00-/:-@\[-^`{-\x7f]+|[@*#?$!-])(?=@(?![A-Za-z]?\})|\*(?!\})|[\x00-\x22$&-).;<>[\]\\`{|\x7f])")
INNER_RE = re.compile(r'\$\{[!#]?(?=["$])')
# a quote (`""`, `"~"`, `"m["`) or no name at all behind the `${`: zsh still takes the flags or the subscript that follow
HIDDEN_RE = re.compile(r"""\$\{[!#]?(?:\$?'|\$?"(?!\$)|\[)""")
INDEX_RE = re.compile(r"""\[(?:[^][(){}'"\\`\n]|\$\{#?\w+(?:\[[@*\w]\])?\}|"[^][(){}'"\\`\n]*")*\](?!@(?![A-Za-z]?\})|[^}#%^,~:=?+/@-])""")
# zsh reads a subscript after a bare name too, `$~x[…]` and `$?[…]` with it, blanks and all; in double quotes past their end
BARE_INDEXED_RE = re.compile(r"\$[#~=^+]*(?:[^\x00-/:-@\[-^`{-\x7f]+|[@*#?$!-])?(?=\[)")
DQ_INDEX_RE = re.compile(r'\[[^]["`\\]*\]')
BARE_INDEX_RE = re.compile(r"""\[(?:[^][\s;&|()<>{}'"\\`]|\$\{#?\w+(?:\[[@*\w]\])?\}|"[\w$]*")*\]""")
# in double quotes, a name or its flags that go on after a continued line: the shell joins the lines first
SPLIT_NAME_RE = re.compile(r'\$[#~=^+]*(?:[^\x00-/:-@\[-^`{-\x7f]+|[@*#?$!-])?(?:\\\n)+[^ \t\n"\\]')
# zsh's flags with no name to stand before: `$~`, `$^` and `$=` leave nothing (`sudo$~ x` runs sudo), and before a `$$` they take
# its first `$` (`$#$$m['$(y)']` is `$#$`, then `$m[…]`). A `$^` with an empty list behind it takes the word's typed letters too
# (`x$^@ y` runs y, and so does `x$^z y` after `typeset -a z`), so none is read
FLAGS_RE = re.compile(r"\$(?:[#+]*[~=^][#~=^+]*(?![^\x00-/:-@\[-^`{-\x7f]|[#~=^+@*?!-])|[#~=^+]+\$\$|[#~=+]*\^)")
# zsh's comment character is the third of this variable, so the text may hold comments the reader does not see
HISTCHARS_RE = re.compile("histchars|HISTCHARS")
# what runs a program once the quotes are off: `$(`, `<(`, `>(`, a backtick, bash 5.3's `${ x; }`
RUNS_RE = re.compile(r"[$<>]\(|`|\$\{[ \t\n|(]")
BRACE_RUNS_RE = re.compile(r"\$\{(?:[ \t\n|(]|\{[^ \t\n]|[!#]?\.|#?[~=^+])")   # and what zsh does: `${(e)y}` runs what y holds, `${~y}` a glob's code
# zsh's `$n:s/1/\$/` writes a typed `$` or `(` into place, and `:&` does it again
MODIFIER_RE = re.compile(r":[gfw]*[s&FW]")
# a bare name with a modifier right behind it, or a subscript or a continued line it may stand behind
MODIFIED_RE = re.compile(r"\$[#~=^+]*(?:[^\x00-/:-@\[-^`{-\x7f]+|[@*#?$!-])?(?:[:[]|\\\n)")
# a typed `$`, `<` or `>` with a `$x` or a `${…}` right behind it, which may put the `(` there (`'$'${n/#/'(x)'}`), and zsh's
# `${${…}…}`, which may write the `$` before a `(` typed earlier (`${${:-'1(x)'}/1/\$}`)
PIECES_RE = re.compile(r"[$<>]\$")
JOINED_RE = re.compile(r"[$<>],|\$\{[!#]?\$")
# to bash `{A..z}` makes a `\` and a backtick too: they undo the quote after them, so `{A..z}'$(x)'` runs x
BRACE_LIST = "a brace list as the program"
MIXED_RANGE_RE = re.compile(r"\{(?:[A-Z]\.\.[a-z]|[a-z]\.\.[A-Z])")


class Unmodelled(Exception):
    """A form outside the grammar. The caller keeps the verdict it has."""


OPENS_RE = re.compile(r"[ \t\n|(]|\\[nt]")   # a `$'\t'` writes the blank too
# the names set_tables() looks for: a table's, with the `[` it stands before (bash's two are tables with none too; `dis_functions`
# and `galiases` hold one of these), and that of zsh's comment characters, which arithmetic sets as well
TABLES = ("functions[", "aliases[", "commands[", "options[", "BASH_CMDS", "BASH_ALIASES")
COMMENTS = ("histchars", "HISTCHARS")
# what may write typed letters in another order, or twice: zsh's nested `${${…}…}`, a `/` right behind a name or its subscript
# (`${n//1/ions[ls]=5,funct}`), `:s`, `:&`, `:W` and `:F` (`:F,1,s/…/` has no colon before its `s`)
WRITES_RE = re.compile(r"\$\{[!#]?(?:\$|(?:[^\x00-/:-@\[-^`{-\x7f]+|[@*#?$!-]):?/)|\]:?/|:[gfw]*[s&FW]")

# what writes letters that stand nowhere: bash's `${!BASH_CM@}` the names that start so, `${m@a}` and `${m@A}` those of an attribute
NEW_LETTERS_RE = re.compile(r"\$\{!\w+[@*]\}|@[aA]\}")
# what may write typed letters in the other case, in their order: `${x:=bash_cmds}` after bash's `declare -u x`
ASSIGNS_RE = re.compile(r"[\w\]]:?=")


# zsh drops a redirect's sign, or the `&` of `2&`, that is glued to the word before it with one of a backtick pair's backslashes behind it
REJOINED_RE = re.compile(r"""(?:[<>][0-9-]*|[0-9]&)\\[\\`$"]""")
NAME_BEHIND_RE = re.compile(r"\$\(\\{4}")   # zsh takes one more level of backslashes off a program's name there
UNIT_RE = re.compile(r"""\\.|`(?:[^`\\]|\\.)*`|[$<>]\(|[()]|\$(?=[,}])|[ \t\n;&|]|'[^']*'|"(?:[^"\\]|\\.)*"|\$?\{|\}|,|\.\.""", re.S)


def splits(typed):
    """Whether bash 3.2 takes the word `typed` apart otherwise than it stands: it opens the brace lists of the whole word before it reads
    a `$(…)` in its double quotes or a `<(…)`. In the first a quote inside such a list pairs otherwise in each copy (`"$("{b" "x,"c d"}")"`
    runs `b x` and `c d`), in the second a blank or an operator splits it (`<({ b ,c x; })` runs c), and in both a `$` at an item's
    end joins what follows the list."""
    lists, quoted, proc, inner = [], False, False, 0   # each open brace: is it a list's, its separators, holds it a quote, a blank
    for m in UNIT_RE.finditer(typed):
        unit, after = m[0], typed[m.end():m.end() + 1]
        if inner or unit == "$(":   # it steps over an unquoted `$(…)`, as over a backtick pair
            inner += (unit[-1] == "(") - (unit == ")")
            continue
        proc = proc or unit in ("<(", ">(")
        quoted = quoted or (unit[0] == '"' and ("$(" in unit or "`" in unit))
        if unit in ("{", "${"):
            alone = after in tuple(" \t\n") and typed[max(m.start() - 1, 0)] in " \t\n"   # a group's, which is no list
            lists.append([unit == "{" and not alone, "", bool(MIXED_RANGE_RE.match(typed, m.start())), after == "#"])
        elif lists and unit == "}":
            bare, marks, quote, blank = lists.pop()
            if bare and ((quoted and quote and marks) or (proc and blank and "," in marks)):
                return True
            if lists:
                lists[-1][2:] = lists[-1][2] or quote, lists[-1][3] or blank
        elif lists and unit in (",", ".."):
            lists[-1][1] += unit
            lists[-1][3] = lists[-1][3] or after == "#"   # a comment in the copy that starts with it
        elif lists and unit == "$":
            lists[-1][2:] = True, True
        elif lists and unit in tuple(" \t\n;&|"):
            lists[-1][3] = True
        elif lists and (unit[0] in "\"'" or unit == "\\'"):
            lists[-1][2] = True
    return False


def set_tables(value):
    """Raises where text the shell may evaluate once more names a table of what names run, a plain read too (`${commands[git]}`),
    or `histchars` in pieces (`hist''chars=5`):
    arithmetic sets one in more spellings than a pattern tells from a read (`functions[ls]=5`, `|=`, `++`, bash's `BASH_CMDS=5`).
    Beside a `$` it is enough that the name's letters stand there in their order, whatever stands between them: an expansion may
    leave nothing, and a flag or a modifier may touch the next letter (`$~1functions[`, `$u:lfunctions[`). Beside an expansion
    that writes letters anew, any order will do, and one that writes letters of its own raises by itself. One that assigns may change their case."""
    bare = re.sub(r"\\\n|\$?['\"]|\\", "", value)
    if NEW_LETTERS_RE.search(bare):
        raise Unmodelled("a table of what names run")
    if "$" not in value:
        table, comment = TABLE_RE.search(bare), HISTCHARS_RE.search(bare)
    elif WRITES_RE.search(bare):
        letters = set(value.upper().lower())   # zsh's `:l` makes an `s` of a `S`, and of a letter past ASCII
        table, comment = (any(letters.issuperset(name.lower()) for name in names) for names in (TABLES, COMMENTS))
    elif "${" in bare and ASSIGNS_RE.search(bare, bare.find("${")):
        value = value.upper().lower()
        table, comment = (any(in_order(name.lower(), value) for name in names) for names in (TABLES, COMMENTS))
    else:
        table, comment = (any(in_order(name, value) for name in names) for names in (TABLES, COMMENTS))
    if table:
        raise Unmodelled("a table of what names run")
    if comment:
        raise Unmodelled("a comment character of the text's own")


def in_order(name, value):
    """Whether the characters of `name` stand in `value` in their order, with anything between them."""
    at = -1
    for c in name:
        at = value.find(c, at + 1)
        if at < 0:
            return False
    return True


def evaluated(value):
    """Raises where a quoted substitution stands in text the shell may evaluate once more, and so run: a `${…}`, an operand
    of `[[`, the file of a `>&`. It is judged as typed. The quotes come off first, with a continued line and an inner `}`,
    since `$` and `(` may stand in two pieces."""
    bare = re.sub(r"\\\n|[\\'\"}]", "", value)
    met = bare.replace("&", "")   # to bash 5.2 an `&` in a replacement is the matched text, which may be empty
    pieces = PIECES_RE.search(met)
    if (RUNS_RE.search(met) or ("(" in met and JOINED_RE.search(met))   # `>& ${x/a/"{$,b}(y)"}`: a brace list joins them
            or (pieces and met.rfind("(") > pieces.start())):
        raise Unmodelled("a quoted substitution the shell may run")
    writes = MODIFIER_RE.search(bare, bare.find("$")) if "$" in bare else None
    if writes and bare.rfind("(") >= writes.end():
        raise Unmodelled("a quoted substitution the shell may run")


def listed(value):
    """evaluated(), where the shell opens a brace list too, a quoted one with it: the file of a `>&`, a number's `for` list. A
    list joins its items to what stands around it (`'<{a,(y)}'`), so one beside a `$`, `<` or `>` raises whatever it holds. A
    range (`{a..b}`) is judged in add(): only zsh's `for` list opens one that makes a `$`; one from a capital to a small
    letter raises in word(). Not for `[[`, which opens none: `=~ [0-9]{1,3}$` is an everyday test."""
    evaluated(value)
    bare = re.sub(r"\\\n|[\\'\"]", "", value)
    if "{" in bare and "," in bare and re.search(r"[$<>]", bare):
        raise Unmodelled("a quoted substitution the shell may run")


def hidden_program(typed):
    """Why the word `typed` names no program that can be read off it, or "": bash or zsh makes another of it first."""
    # with the quotes off and an escaped dot kept: zsh opens `su{d'.'.d}o` too
    lists = re.sub(r"\\(\.)|\\.|\$\{|\$?['\"]", r"\1", typed, flags=re.S).partition("{")[2]
    if "," in lists or ".." in lists:
        return BRACE_LIST   # `{sudo,} x` runs `sudo x`
    if typed[:1] == "{":
        return "a group with no blank"   # `{x y}` runs `x y` in zsh
    own, bare = OWN_EQUALS_RE.match(typed), NO_QUOTES_RE.sub("", typed)
    return "a program after a =" if bare[:1] in ("=", "$") and "=" in (typed[own.end():] if own else bare) else ""


def lean(text):
    """`text` with each substitution that was read as a bare `$()`: its commands are judged on their own."""
    return READ_RE.sub("$()", text)


class Word:
    """One word: where it stands in the text, and its value with the quotes taken off. A variable stays as typed and a
    substitution is `$()`; `subs` holds what each runs, in order, as something with `cmds` and the `text` they stand in.
    `quoted` when any part of it was quoted, so that `\\if` is no keyword."""
    __slots__ = ("start", "end", "value", "quoted", "subs")

    def __init__(self, start, end, value, quoted, subs):
        self.start, self.end, self.value, self.quoted, self.subs = start, end, value, quoted, subs


class Cmd:
    """One simple command, or a mark: a group's start (`(`, `{`, `if`, `while`, `until`, a `for` with its header) or its end.

    kw       the keywords before it (`then`, `!`, `time` with its own `-p` and `--`), or the mark's own
    assigns  its leading assignments; for a `for`, the words of its header
    words    the command and its arguments; a `[[ … ]]`'s words, its operators left out
    redirs   (operator, descriptor as typed, target Word), in order; a group's are on its end
    pipe     the pipe it stands in, a number; `stage` its place there, from 0; `amp` when a `|&` leads into it. A group's
             two marks stand where the group does, and what it holds in pipes of its own
    closed   true for a group's end and a `[[ … ]]`: only a redirect, an operator or a keyword may follow
    lead     true while zsh may still start a command: no word yet, or `time`, `!` and assignments alone"""
    __slots__ = ("kw", "assigns", "words", "redirs", "pipe", "stage", "amp", "closed", "lead")

    def __init__(self, pipe, stage, amp):
        self.kw, self.assigns, self.words, self.redirs = [], [], [], []
        self.pipe, self.stage, self.amp, self.closed, self.lead = pipe, stage, amp, False, True


def timed(kw):
    """Whether zsh reads a program where bash still reads the `time` keyword: after `-p`, `--` or a second `time`."""
    return "-p" in kw or "--" in kw or kw.count("time") > 1


class _List:
    """The list of commands being read: the command under construction, its place in its pipe, the open groups. `cmds` holds
    the commands and marks read, in the order they stand; `text`, once a substitution's list ends, the text they stand in."""

    def __init__(self, scan):
        self.cmds, self.text = [], ""
        self.scan, self.cur, self.groups, self.under = scan, None, [], False   # under: inside a group that a `time` measures
        self.new_pipe()

    def new_pipe(self):
        self.scan.pipes += 1
        self.pipe, self.stage, self.amp, self.piped, self.clock = self.scan.pipes, 0, False, False, False   # clock: it has a `time`

    def here(self):
        if self.cur is None:
            self.cur = Cmd(self.pipe, self.stage, self.amp)
        return self.cur

    def finish(self):
        cur, self.cur = self.cur, None
        if cur is not None and (cur.kw or cur.words or cur.assigns or cur.redirs):
            self.scan.add(cur)
            self.cmds.append(cur)

    def end(self):
        """A `;`, `&`, `&&`, `||` or line end: the command ends, and its pipe with it."""
        self.finish()
        self.new_pipe()

    def next_stage(self, amp):
        """A `|` or `|&`."""
        self.finish()
        self.stage, self.amp, self.piped = self.stage + 1, amp, True

    def open(self, mark, closer):
        """A group's start: a mark of its own, then pipes of its own."""
        if len(self.groups) >= MAX_DEPTH:
            raise Unmodelled("nested too deep")
        self.groups.append((closer, self.pipe, self.stage, self.amp, self.clock, self.under))
        self.under = self.under or self.clock
        self.here().kw.append(mark)
        if mark != "for":   # its header is read first
            self.end()

    def close(self, closer):
        """A group's end, where the group stood: its redirects are kept on it, and a `|` goes on from there."""
        self.finish()
        if not self.groups or self.groups[-1][0] != closer:
            raise Unmodelled("a stray " + closer)
        _, self.pipe, self.stage, self.amp, self.clock, self.under = self.groups.pop()
        self.here().kw.append(closer)
        self.cur.closed = True

    def timed(self, kw):
        """timed(), and any `time` in a group that another one measures: a program to zsh too."""
        return timed(kw) or (self.under and "time" in kw) or self.program(kw)

    def program(self, kw):
        """Whether the `time` in `kw` is a program to bash 3.2: right after `if`, `elif`, `while`, `until` or `!`."""
        if "time" not in kw:
            return False
        at, cmds = kw.index("time"), self.cmds   # a group's start is a mark of its own, the last one kept
        return kw[at - 1] in ("!", "elif") if at else bool(cmds) and cmds[-1].kw[-1:] in (["if"], ["while"], ["until"])

    def open_paren(self):
        cur = self.cur
        if cur is not None and (cur.words or cur.assigns or cur.redirs or cur.closed):
            raise Unmodelled("an array, a function or a glob group")
        if cur is not None and self.timed(cur.kw):
            raise Unmodelled("a group or a test after time's option")   # `time -p (|# ); x; (b`, a line end, `)`: a glob group to zsh
        self.finish()   # `if (x)`, `! (x)`: the keywords end here
        self.open("(", ")")

    def keyword(self, name):
        if self.cur.closed:   # `fi fi`, `(x) then y`, `[[ x ]] then y`: what closed is a command of its own
            if self.cur.kw[-1:] in (["fi"], ["done"]) and name not in CLOSERS:
                raise Unmodelled("a keyword right after fi or done")   # `if for q in 1; do a; done then [[ b || x ]]`, a line end, `fi`: zsh runs x
            self.end()
        if name in GROUPS and self.timed(self.here().kw):
            raise Unmodelled("a group or a test after time's option")   # `time -p { [[ a || x ]]`, a line end, `}`: x runs in zsh, from a file
        if name in GROUPS:
            self.open(name, GROUPS[name])
        elif name in CLOSERS:
            self.close(name)
        else:
            self.here().kw.append(name)
            self.clock = self.clock or name == "time"


class Scan:
    """One pass over shell text: `cmds` holds its commands and marks, in the order they stand, a substitution's on its Word.
    In `text` a substitution that was read is blanked, at its own length, so that what judges a text again sees none of it.
    `outer`: the Scan whose backtick pair holds this text, and `depth` how many substitutions and `${…}` are around it."""

    def __init__(self, text, outer=None, depth=0):
        if len(text) > MAX_CHARS:
            raise Unmodelled("too long")
        if "\0" in text:
            raise Unmodelled("a NUL")   # bash drops it from a script it reads, so `z\0x` runs zx
        if HISTCHARS_RE.search(text):
            raise Unmodelled("a comment character of the text's own")
        self.text, self.n, self.cmds, self.depth, self.subs = text, len(text), [], depth, []
        self.pipes, self.left = (outer.pipes, outer.left) if outer else (0, MAX_CMDS)
        self.braced = False   # inside a `${…}`, up to a `$(…)` in it
        self.within = False   # inside a `$(…)` that a `${…}` holds: bash 3.2 ends the `${…}` at a bare `}` there, and drops the quotes of a `$'…'`
        self.kept = []   # where a quote keeps a `$` from the first reading
        self.ansis = []   # each `$'…'`: its start, its end and its value
        self.bare, self.out = -1, False   # where the word being read has its first `$x` with no braces, and whether one stands outside double quotes

    def again(self, i, j, judge=evaluated):
        """evaluated() or listed() of the text from `i` to `j`, set_tables() and joined()."""
        for text in self.typed(i, j):
            judge(text)
            set_tables(text)
        self.joined(i, j)

    def typed(self, i, j):
        """The text from `i` to `j` as it stands and, where a `$'…'` stands in it, with the value of each in its place. A substitution that was read is
        an expansion like another (`$?`)."""
        at, end = bisect_left(self.ansis, (i,)), bisect_left(self.ansis, (j,))
        if at == end:
            return [READ_RE.sub("$?", self.text[i:j])]
        out, k = [], i
        for start, stop, val in self.ansis[at:end]:
            out += self.text[k:start], val
            k = stop
        return [READ_RE.sub("$?", text) for text in (self.text[i:j], "".join(out) + self.text[k:j])]

    def joined(self, i, j):
        """Raises where a quote keeps a `$` for the second reading and a `{` with a blank, a `|` or a `(` stands behind it: bash 5.3
        runs `${ x; }`, and what stands between the two may leave nothing (`'${'$u' x; }'`)."""
        at = bisect_left(self.kept, i)
        k = self.text.find("{", self.kept[at], j) if at < len(self.kept) else -1
        if k >= 0 and OPENS_RE.search(self.text, k, j):
            raise Unmodelled("a quoted substitution the shell may run")

    # ---- words -------------------------------------------------------------------------------------------------
    def blanks(self, i):
        """Past blanks and continued lines."""
        while i < self.n and (self.text[i] in " \t" or self.text.startswith("\\\n", i)):
            i += 2 if self.text[i] == "\\" else 1
        return i

    def apart(self, i):
        """`i`, where an operator ends; raises when a continued line there joins it to another operator's character."""
        j = i
        while self.text.startswith("\\\n", j):
            j += 2
        if j > i and self.text[j:j + 1] in tuple(";&|()<>"):
            raise Unmodelled("a continued line inside an operator")
        return i

    def word(self, i):
        text, start, val, quoted, braces, stray = self.text, i, [], False, 0, False
        self.bare, self.out, self.subs = -1, False, []
        while i < self.n and text[i] not in " \t\n;&|()":
            c = text[i]
            if c in "<>":
                if text[i + 1:i + 2] != "(":
                    break
                i = self.sub(i, val, self.depth)
                continue
            if c == "\\":
                if i + 1 == self.n:
                    raise Unmodelled("a backslash ends the text")
                if text[i + 1] == "\n":
                    if text[i + 2:i + 3] in ("", *" \t\n;&|)"):
                        break   # the word ends with its line
                    raise Unmodelled("a continued line inside a word")   # `2`, then `>f`; `x`, then `=1`
                if self.depth and text[i + 1] in " \t" and text[i + 2:i + 3] == "#":
                    raise Unmodelled("a # behind a blank in a substitution")   # a comment to bash 3.2 as it looks for the `)`
                self.keep(i, i + 2)
                val.append(text[i + 1])
                i, quoted = i + 2, True
            elif c == "'":
                j = self.squote(i)
                val.append(text[i + 1:j - 1])
                i, quoted = j, True
            elif c == '"':
                i, quoted = self.dquote(i + 1, val, self.depth), True
            elif c == "$":
                quoted = quoted or text[i + 1:i + 2] in ("'", '"')
                i = self.dollar(i, val, False, self.depth)
            elif c == "`":
                i = self.backtick(i, val, False, self.depth)
            else:
                m = PLAIN_RE.match(text, i)
                if MIXED_RANGE_RE.search(m[0]):
                    raise Unmodelled("a range that makes a quote")
                if self.within and "}" in m[0]:
                    raise Unmodelled("a } in a substitution in a ${")
                for b in re.findall(r"[{}]", m[0]):
                    braces += 1 if b == "{" else -1
                    stray = stray or braces < 0
                val.append(m[0])
                i = m.end()
        if self.subs and splits(text[start:i]):
            raise Unmodelled("a brace list in a quoted substitution")
        text = self.text   # what was read in it is blanked now
        takes = MODIFIED_RE.search(text, self.bare, i) if self.bare >= 0 else None
        if takes:
            tail = text[takes.end() - 1:i]
            writes = re.search(r":[gfw]*[sW]", tail)   # a `s` needs no colon behind `:W,_,`
            # with each name in double quotes the `:s` runs a subscript alone, so `"$host:status (ok)"` is read
            if "F" in tail or (writes and (self.out or re.search(r"[\[{]", tail[writes.end():]))):
                self.again(self.bare, i)   # zsh's `$x:F:'m[$(y)]':h` runs y, and so do `$x:s/1/$'x[$(y)]'/` and `"$m[@]:s/p/"$'x[$(y)]'/`
        if stray and text[start:i] != "}":
            raise Unmodelled("a } that opens nowhere")   # `{ x y} always { z; }`: zsh's group ends there
        if text.startswith("&>", i) and text[start:i].isdigit():
            raise Unmodelled("a digit before &>")   # a word to bash, the descriptor to zsh
        return Word(start, i, "".join(val), quoted, self.subs)

    def spend(self, depth=0):
        """Count one command, group or substitution against the caps."""
        self.left -= 1
        if self.left < 0:
            raise Unmodelled("too many commands")
        if depth > MAX_DEPTH:
            raise Unmodelled("nested too deep")

    def hold(self, sub, i, j, val):
        """Keep `sub`, what the substitution from `i` to `j` runs, on the word being read, and blank its text."""
        self.subs.append(sub)
        val.append("$()")
        self.text = self.text[:i] + "\0" + "\1" * (j - i - 1) + self.text[j:]
        return j

    def sub(self, i, val, depth):
        """Past the `$(`, `<(` or `>(` at `i`: a list of commands in a shell of its own."""
        self.spend(depth + 1)
        around, kept, ansis = (self.bare, self.out, self.subs, self.depth, self.braced, self.within), len(self.kept), len(self.ansis)
        self.depth, self.braced, self.within = depth + 1, False, self.within or self.braced
        lst, j = self.commands(i + 2, True)
        lst.text = self.text
        self.bare, self.out, self.subs, self.depth, self.braced, self.within = around
        del self.kept[kept:], self.ansis[ansis:]   # they are inside, and judged there
        return self.hold(lst, i, j, val)

    def backtick(self, i, val, dq, depth):
        """Past the backtick pair at `i`, a text of its own once its backslashes are off: in double quotes that of a `\\"` too.
        A line end goes with its backslash, before any comment is read."""
        self.spend(depth + 1)
        m = BACKTICK_RE.match(self.text, i)
        if not m:
            raise Unmodelled("a substitution never closes")
        if self.braced and not re.fullmatch(r"(?:[^\\]|\\[\\`$\n])*", m[1]):   # bash 3.2 keeps or drops any other backslash, by the quotes around
            raise Unmodelled("a backslash in a backtick pair in a ${")
        if REJOINED_RE.search(m[1].replace("\\\n", "")):
            raise Unmodelled("a backslash behind a redirect in a backtick pair")
        if NAME_BEHIND_RE.search(m[1]) or NAME_BEHIND_RE.search(m[1].replace("\\\n", "")):
            raise Unmodelled("backslashes behind a $( in a backtick pair")
        inner = Scan(re.sub(r'\\([`\\$"\n])' if dq else r"\\([`\\$\n])", lambda e: e[1].strip("\n"), m[1]), self, depth + 1).parse()
        self.pipes, self.left = inner.pipes, inner.left
        return self.hold(inner, i, m.end(), val)

    def squote(self, i):
        """Past the single quote that opens at `i`."""
        j = self.text.find("'", i + 1)
        if j < 0:
            raise Unmodelled("a quote never closes")
        self.keep(i, j)
        return j + 1

    def keep(self, i, j):
        """Note the first `$` from `i + 1` to `j`, which a quote or a backslash keeps."""
        k = self.text.find("$", i + 1, j)
        if k >= 0:
            self.kept.append(k)

    def dquote(self, i, val, depth):
        """Past the double quote that opened before `i`; what it holds goes to `val`."""
        text = self.text
        while i < self.n:
            c = text[i]
            if c == '"':
                return i + 1
            if c == "\\":
                nxt = text[i + 1:i + 2]
                self.keep(i, i + 2)
                val.append("" if nxt == "\n" else nxt if nxt in '$`"\\' else c + nxt)
                i += 2
            elif c == "$":
                i = self.dollar(i, val, True, depth)
            elif c == "`":
                i = self.backtick(i, val, True, depth)
            else:
                m = DQ_PLAIN_RE.match(text, i)
                val.append(m[0])
                i = m.end()
        raise Unmodelled("a quote never closes")

    def dollar(self, i, val, dq, depth):
        """Past the `$` at `i` and what it takes. `dq`: inside double quotes, where `$'` and `$"` are plain."""
        text, nxt = self.text, self.text[i + 1:i + 2]
        if text.startswith("$((", i):
            m = SUM_RE.match(text, i)
            if not m:
                raise Unmodelled("arithmetic")
            self.spend()
            set_tables("$" + m[1])   # `$((BASH_CMDS=5))`
            return self.hold(_List(self), i, m.end(), val)
        if nxt == "(":
            return self.sub(i, val, depth)
        if nxt == "[":
            raise Unmodelled("arithmetic")
        if text.startswith("\\\n", i + 1):
            raise Unmodelled("a $ before a continued line")   # the shell joins the lines first: `$`, then `(x)`, runs x
        if nxt == "{":
            held, self.braced = self.braced, True
            j = self.brace(i, dq, depth + 1)
            self.braced = held
            val.append(lean(self.text[i:j]))
            return j
        m = BARE_INDEXED_RE.match(text, i)
        if m and not (DQ_INDEX_RE if dq else BARE_INDEX_RE).match(text, m.end()):
            raise Unmodelled("a subscript")   # `$x['$(y)']` runs y in zsh
        if m:
            set_tables((DQ_INDEX_RE if dq else BARE_INDEX_RE).match(text, m.end())[0])   # `$path[hist${u}chars=5]`
        if dq and SPLIT_NAME_RE.match(text, i):
            raise Unmodelled("a continued line inside a name")   # `"$x`, then `[\$(y)]"`
        if FLAGS_RE.match(text, i):
            raise Unmodelled("a flag with no name")
        if text.startswith("$${", i):
            raise Unmodelled("a $$ before a {")   # zsh reads `$${x # }` as one word
        if self.depth and text.startswith(("$$(", "$$[") if dq else '$$"', i):   # outside a substitution they are read, as before one was
            raise Unmodelled("a $$ in a substitution")   # bash 3.2 takes a `$(` there as it looks for the closing quote, and runs b for `$$"b"`
        if text.startswith("$$'", i) and not dq:
            raise Unmodelled("a $$ before a quote")   # zsh reads the `$'…'` there, where a `\\'` ends nothing
        if nxt in (",", "}") and not dq:
            raise Unmodelled("a $ at a brace list's edge")   # `{$,a}{x:…}` is a `${x:…}` to bash
        if nxt == "'" and not dq:
            if self.within:
                raise Unmodelled("a $'…' in a substitution in a ${")
            return self.ansi(i, val)
        if nxt == '"' and not dq:
            return i + 1   # `$"…"`: a plain double quote, read next
        if self.bare < 0:
            self.bare = i
        self.out = self.out or not dq
        m = PARAM_RE.match(text, i + 1)
        if not m and nxt in tuple('"}&\\'):   # `"m[$"$u"{ x; }]"`; a `&` in a replacement, and the backslash of `$\{`, leave nothing
            self.kept.append(i)
        val.append(text[i:m.end()] if m else "$")
        return m.end() if m else i + 1

    def ansi(self, i, val):
        """Past a `$'…'`, its escapes read."""
        m = ANSI_RE.match(self.text, i)
        if not m:
            raise Unmodelled("a quote never closes")

        def plain(escape):
            if escape[1] not in ANSI_ESCAPES:
                raise Unmodelled("an escape in $'…'")
            return ANSI_ESCAPES[escape[1]]

        self.keep(i, m.end())
        val.append(re.sub(r"\\(.)", plain, m[1], flags=re.S))
        self.ansis.append((i, m.end(), val[-1]))
        return m.end()

    def brace(self, i, dq, depth):
        """Past the `${…}` at `i`: its first bare `}` closes it, quotes and inner `${…}` skipped."""
        if depth > MAX_DEPTH:
            raise Unmodelled("nested too deep")
        text, j = self.text, i + 2
        if BRACE_RUNS_RE.match(text, i):
            raise Unmodelled("a substitution")
        if HIDDEN_RE.match(text, i):
            raise Unmodelled("a subscript")   # `"${""m[}"'$(x)'"]}"` runs x in zsh, and `${""~u:-'*(+x)'}`
        name, inner = INDEXED_RE.match(text, i), INNER_RE.match(text, i)
        if name and not INDEX_RE.match(text, name.end()):
            raise Unmodelled("a subscript")
        while j < self.n and text[j] != "\n":
            c = text[j]
            if inner and j > inner.end():   # what follows the inner one
                if c in "\"'\\" or (c == "[" and not INDEX_RE.match(text, j)):
                    raise Unmodelled("a subscript")
                inner = None
            if c == "}":
                self.again(i, j)   # `${x:'m[$(y)]'}` runs y
                return j + 1
            if c == "\\":
                if text[j + 1:j + 2] == "\n":
                    raise Unmodelled("a continued line inside a word")
                self.keep(j, j + 2)
                j += 2
            elif c == "'":
                if dq:   # a quote after `%` or `#`, a plain character after `:-`
                    raise Unmodelled("a single quote in a quoted ${")
                j = self.squote(j)
            elif c == '"' and inner:   # it holds the inner one alone: `${"${m}["}'$(x)'"]"` runs x in zsh
                j = self.dollar(j + 1, [], True, depth) + 1
                if text[j - 1:j] != '"':
                    raise Unmodelled("a subscript")
            elif c == '"':
                j = self.dquote(j + 1, [], depth)
            elif c == "$":
                j = self.dollar(j, [], dq, depth)
            elif c == "`":
                j = self.backtick(j, [], dq, depth)
            elif c in "<>" and text[j + 1:j + 2] == "(":   # `"${x#<(y)}"` runs y inside quotes too
                raise Unmodelled("a substitution")
            elif c in "({" and not dq:
                raise Unmodelled("a group in a ${")   # zsh runs y in `${x:-=(y)}`, and ends `${x:-{y}` one `}` later
            elif c in "<>({":
                j += 1
            else:
                k = BRACE_PLAIN_RE.match(text, j).end()
                if self.depth and not dq and (")" in text[j:k] or re.search(r"[ \t]#", text[j - 1:k])):
                    raise Unmodelled("a ) or a # in a ${ in a substitution")   # bash 3.2 ends the `$(…)` at the one, and at the other reads a comment
                j = k
        raise Unmodelled("a ${ never closes")

    # ---- commands ----------------------------------------------------------------------------------------------
    def parse(self):
        self.cmds = self.commands(0, False)[0].cmds
        return self

    def commands(self, i, inside):
        """The list of commands from `i` to the end of the text, or `inside` a substitution to its `)`, and where it ends."""
        lst = _List(self)
        while True:
            i = self.blanks(i)
            if i >= self.n:
                if inside:
                    raise Unmodelled("a substitution never closes")
                break
            c, two = self.text[i], self.text[i:i + 2]
            if inside and c == ")" and not lst.groups:
                i += 1
                break
            redir = None if PROCESS_RE.match(self.text, i) else REDIR_RE.match(self.text, i)
            if c == "#":
                j = self.text.find("\n", i)
                j = self.n if j < 0 else j
                if inside and re.search(r"""['"()`}]|\\$""", self.text[i:j]):
                    raise Unmodelled("a quote in a comment in a substitution")
                i = j
            elif redir:
                i = self.redirect(redir, lst.here())
            elif c in "\n;&|()":
                i = self.operator(i, c, two, lst)
            else:
                i = self.argument(i, lst)
        lst.end()
        if lst.groups:
            raise Unmodelled("a group never closes")
        return lst, i

    def operator(self, i, c, two, lst):
        if two in (";;", ";&"):
            raise Unmodelled("case")
        if two == "((":
            raise Unmodelled("arithmetic")
        if two in ("&!", "&|"):
            raise Unmodelled("zsh's &!")
        if c == "(":
            lst.open_paren()
        elif c == ")":
            lst.close(")")
        elif c == "|" and two != "||":
            lst.next_stage(two == "|&")
        elif c not in "\n;" or not lst.piped or lst.cur is not None:   # `a |` goes on over the line end, and in zsh over a `;`
            lst.end()
        return self.apart(i + (2 if two in ("&&", "||", "|&") else 1))

    def redirect(self, m, cmd):
        """A redirect and its target, kept on its command."""
        op = m[2] or m[3]
        if op == "<<":
            raise Unmodelled("a here-document")
        if NUMERIC_GLOB_RE.match(self.text, m.end(1) if m[2] else m.start()):
            raise Unmodelled("a numeric glob")
        if len(m[1] or "") > 1:
            raise Unmodelled("a descriptor of two digits")   # a word to zsh, and past 2147483647 to bash
        i = self.blanks(self.apart(m.end()))
        w, first = self.word(i), self.text[i:i + 1]
        if w.end == w.start or first == "#":
            raise Unmodelled("a redirect with no target")
        if first == "!":
            raise Unmodelled("a redirect to !")   # zsh's `>! f` writes f
        if op in (">&", "<&") and first == "-" and w.end > i + 1:
            raise Unmodelled("a word after a closed descriptor")   # `>&-x y` runs `x y`
        if op in (">&", "<&") and re.fullmatch(r"[0-9]+-", w.value):
            raise Unmodelled("a descriptor that is moved")   # `>&2-`: zsh writes the file `2-`
        if op == ">&":
            self.again(w.start, w.end, listed)
            if re.search(r"""['"\\]""", w.value):
                raise Unmodelled("a name bash takes the quotes off twice")   # `>& "'f'"` writes f, and `'f'` in zsh
        cmd.redirs.append((op, m[1] or "", w))
        return w.end

    def argument(self, i, lst):
        """A word: a keyword, an assignment or an argument, by where it stands in its command."""
        cmd = lst.here()
        header = cmd.kw[-1:] == ["for"]
        lead = cmd.lead and not header and not cmd.closed
        subscript = SUBSCRIPT_RE.match(self.text, i) if lead else None
        if subscript and not subscript[1]:
            raise Unmodelled("a subscript")
        w = self.word(i)
        after = self.blanks(w.end)   # zsh takes `{fd} >f` too, and `{fd}&>f`
        if self.text.startswith(("<", ">", "&>"), after) and FD_NAME_RE.fullmatch(self.text, w.start, w.end):
            raise Unmodelled("a redirect that names its descriptor")
        inside = header or ((cmd.words or cmd.assigns) and not cmd.closed)
        name = "" if inside or w.quoted else w.value   # what may be a keyword here
        if lead and (cmd.assigns or cmd.words) and not w.quoted and w.value in ZSH_KEYWORDS:
            # `if x=1 if y; then z; fi` runs y in zsh, and so do `if x=1 time if y; …` and `a | time ! [[ 'm[$(y)]' -eq 1 ]]`
            raise Unmodelled("a keyword after an assignment" if cmd.assigns else "a keyword after a piped time")
        if name == "time" and lst.stage and not cmd.kw:
            name = ""   # after a `|` it is the program to bash; to zsh the keyword still, its command in the words
        if name in KEYWORDS and name != "{" and self.text.startswith("(", w.end):
            raise Unmodelled("an array, a function or a glob group")   # `!(a # )`: one word to zsh, and to bash under extglob
        if name in UNMODELLED_HEADS:
            raise Unmodelled(name)
        if not cmd.redirs and not cmd.closed and (cmd.kw[-1:], name) in TIME_OPTIONS:
            cmd.kw.append(name)
            return w.end
        if cmd.redirs and (name in KEYWORDS or name == "[["):
            raise Unmodelled("a keyword after a redirect")
        if name in KEYWORDS:
            lst.keyword(name)
            return w.end
        if cmd.closed:
            raise Unmodelled("words after a group or a test")
        if self.text[w.start:w.end] == "}":
            raise Unmodelled("a } that opens nowhere")
        if name == "[[":
            if lst.timed(cmd.kw):
                raise Unmodelled("a group or a test after time's option")   # `time -p [[ a || x ]]` runs x in zsh
            if self.text[w.end:w.end + 1] in tuple("()|&<>"):
                raise Unmodelled("a [[ with no blank")   # `[[<-> & x ]]` and `[[(a) & x ]]` run x in zsh
            cmd.words.append(w)
            return self.test(w.end, cmd)
        named = ASSIGN_RE.match(self.text, w.start, w.end) if lead else None
        assigns = named and not cmd.words   # behind a piped `time` it is an argument to bash
        on = not w.quoted and w.value in ("time", "!")   # zsh reads on for a command
        if lead and on and w.value == "time":   # to zsh the keyword still, and it measures the later stages
            lst.clock = True   # `a | time b | { time [[ c || x ]]; }`
        if lead and not cmd.words and w.value[:1] == "-" and "time" in cmd.kw:
            raise Unmodelled("an option of the program time")   # bash 3.2 runs x in `if time -o f x`, zsh in `time time -o f x`, bash's posix mode and dash in any
        if lead and not named and not on:   # the program, behind a piped `time` too: zsh's keyword there
            hidden = hidden_program(lean(self.text[w.start:w.end]))
            if hidden:
                raise Unmodelled(hidden)
            if ZSH_ASSIGN_RE.match(self.text, w.start, w.end):
                raise Unmodelled("an assignment to zsh alone")
        if named and named[1] == "STTY":
            raise Unmodelled("a value zsh runs")   # `STTY='sane; y' a` runs y first in zsh, on a terminal
        if named and named[1] in INTEGERS:
            self.again(w.start, w.end)
        if named and "[" in named[0]:
            set_tables(self.text[w.start:self.text.index("]", w.start)])   # it is arithmetic too: `m[BASH_CMDS=5]=1`
        if named and TABLE_RE.match(self.text, w.start):
            raise Unmodelled("a table of what names run")   # `functions[ls]='x'; ls` runs x in zsh
        cmd.lead = lead and (bool(named) or on)
        (cmd.assigns if assigns else cmd.words).append(w)
        return w.end

    def test(self, i, cmd):
        """Past a `[[ … ]]`, its words kept: its `(`, `|`, `<` and `&&` are the test's own."""
        start, depth, due = i, 0, True   # due: a condition is, so zsh takes a `]]` there as a word of it
        operand = i   # where the text with no blank in it starts: a name and its `[` stand in one, whatever the `[` holds
        while True:
            before, i = i, self.blanks(i)
            if not depth and re.search(r"[ \t]", self.text[before:i]):   # to zsh a blank inside `( … )` ends no word
                for text in self.typed(operand, before):
                    set_tables(text)
                operand = i
            two = self.text[i:i + 2]
            if two[:1] in ("", "\n", ";", "#"):
                raise Unmodelled("a [[ never closes")
            if two == "=(" and self.text[i - 1] != ")":   # not the everyday `=~ ^([^=]+)=(.*)$`
                raise Unmodelled("a substitution")   # `! [[ -e =(x) ]]` runs x in zsh
            if two[0] in "()|&<>" and two not in ("<(", ">("):   # `[[ -e <(x) ]]` runs x
                depth += {"(": 1, ")": -1}.get(two[0], 0)
                due = two[0] in "(|&"
                i = self.apart(i + 1)
                continue
            w = self.word(i)
            self.joined(w.start, w.end)
            cmd.words.append(w)
            i = w.end
            if w.value == "]]" and not w.quoted:
                if not re.search(r"[ \t]", self.text[before:w.start]):
                    raise Unmodelled("a ]] with no blank before it")   # `[[ a =~ (x)]] || y ]]`: bash's pattern goes on
                if depth:
                    raise Unmodelled("a ]] inside a group")   # `[[ a =~ (x ]] # ) ]]; y` runs y
                if due:
                    raise Unmodelled("a ]] where a condition is due")   # `[[ ]] && 'm[$(x)]' -eq 1 && -n a ]]`: one test to zsh, and x runs
                for text in self.typed(start, w.start):
                    evaluated(text)   # whole: `[[ 'm[$(x)]' -eq 1 ]]` runs x, zsh in `m[\$(x)]` too
                cmd.closed = True
                return i
            due = due and w.value == "!" and not w.quoted

    def add(self, cmd):
        """Judge a command that is read whole; each counts against the cap, a keyword that stands alone too, a group's end
        with its start."""
        if cmd.kw[-1:] == ["for"]:
            head = cmd.words
            if not head or not NAME_RE.fullmatch(head[0].value) or (head[1:] and (head[1].quoted or head[1].value != "in")):
                raise Unmodelled("a for header")   # `for x do y; done` too
            if TABLE_RE.match(head[0].value):
                raise Unmodelled("a table of what names run")   # `for BASH_CMDS in /x; do 0; done` runs x in bash
            if head[0].value in INTEGERS:
                for w in head[1:]:
                    typed = self.text[w.start:w.end]
                    if "{" in NUMBER_LIST_RE.sub("", typed):
                        raise Unmodelled("a quoted substitution the shell may run")
                    self.again(w.start, w.end, listed)
            cmd.assigns, cmd.words = head, []
        if not (cmd.closed and cmd.kw[-1:] and cmd.kw[-1] in CLOSERS):
            self.spend()


def scan(command):
    """The Scan of `command`, its commands in `cmds`. Raises Unmodelled."""
    return Scan(command).parse()


# ---- the offers ----------------------------------------------------------------------------------------------------
# what starts the program behind it, by its last name; `noglob` and a lone `-` are zsh's own
WRAPPERS = {"env", "command", "exec", "nohup", "time", "sudo", "nice", "timeout", "xargs", "caffeinate", "stdbuf", "setsid",
            "flock", "ionice", "chrt", "noglob", "-"}
# the options that take the next word as their value (GNU's, util-linux's and the Macs'); one that takes only a glued value
# (`xargs --max-lines=2`) is none of them
WRAPPER_VALUES = {
    "nice": {"-n", "--adjustment"}, "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "xargs": {"-n", "-I", "-P", "-L", "-s", "-E", "-d", "-J", "-a", "-S", "-R", "--max-args", "--max-procs", "--max-chars",
              "--arg-file", "--delimiter", "--process-slot-var"},
    "env": {"-u", "-C", "-S", "-P", "-a", "--unset", "--chdir", "--split-string", "--argv0"}, "caffeinate": {"-t", "-w"}, "exec": {"-a"},
    "sudo": {"-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-T", "-U", "-R", "--user", "--group", "--close-from", "--chdir",
             "--host", "--prompt", "--role", "--type", "--command-timeout", "--other-user", "--chroot"},
    "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"}, "time": {"-f", "-o", "--format", "--output"},
    "flock": {"-w", "-E", "--wait", "--timeout", "--conflict-exit-code"},
    "ionice": {"-c", "-n", "-p", "-P", "-u", "--class", "--classdata", "--pid", "--pgid", "--uid"},
    "chrt": {"-T", "-P", "-D", "--sched-runtime", "--sched-period", "--sched-deadline"}}
ENV_ASSIGN_RE = re.compile(r"[^=]+=", re.S)   # to env and sudo any word with a `=` past its start
EXPANSIONS_RE = re.compile(r"\$(?:\w+|[@*#?$!-]|\{[^{}]*\}|\(\))(?:\[[^][]*\])?")

# One command to judge. words: the program and its arguments, the quotes off; typed: the same as it stands in the text, to
# its last word or redirect; here: the folder a literal `cd` left it in
Offer = namedtuple("Offer", "words typed here")


def takes_next(option, valued):
    """Whether `option` takes the next word as its value: `-u r` and `-nu r` do, `-ur` and `--user=r` do not."""
    if option[:2] == "--":
        return option in valued
    return next((k for k, c in enumerate(option[1:], 1) if "-" + c in valued), 0) == len(option) - 1 > 0


def program_at(words, typed):
    """Where in `words` the program stands behind its wrappers, their options and assignments; len(words) where there is none
    (`sudo -i`, `command -v x`), and where a brace list or zsh's `=x` stands so that another word may be it (`sudo {x,} y`)."""
    i, n = 0, len(words)
    while i < n and os.path.basename(words[i]) in WRAPPERS:
        name, i = os.path.basename(words[i]), i + 1
        first = i
        while i < n and words[i][:1] == "-" and words[i] != "--":
            if name == "command" and re.search("[vV]", words[i]):
                return n
            i += 2 if takes_next(words[i], WRAPPER_VALUES.get(name, ())) else 1
        i += words[i:i + 1] == ["--"]
        i += name in ("timeout", "flock") or (name == "chrt" and bool(re.match(r"[\d$]", "".join(words[i:i + 1]))))
        if any(hidden_program(t) == BRACE_LIST for t in typed[first:i]):
            return n
        while name == "time" and typed[i:i + 1] == ["!"]:   # behind a `|` zsh reads the keyword, and on: `a | time ! x=1 y`
            i += 1
        assigns = ENV_ASSIGN_RE if name in ("env", "sudo") else ASSIGN_RE
        while i < n and assigns.match(words[i]):
            i += 1
    for t in typed[i:]:
        if hidden_program(t):
            return n
        left, bare = 1, NO_QUOTES_RE.sub("", t)
        while left:
            bare, left = EXPANSIONS_RE.subn("", bare)
        if bare:
            break   # a word that is all expansions may come out empty: the next one is the program then
    return min(i, n)


def offers(command, cwd):
    """The Offers of `command` as run in the folder `cwd`, a test and a `cd` left out. A wrapper's own name is never one. A `cd` to
    a literal folder moves what follows, to the end of its `( … )` or its substitution; any other leaves the folder, as the
    hook's own walk does. A substitution's commands come before the command that holds it, and start in its folder."""
    out = []
    _offered(scan(command), cwd, out)
    return out


def _offered(read, here, out):
    """offers() of one list of commands, `read`, which starts in the folder `here`: each goes to `out`."""
    around = []
    for cmd in read.cmds:
        mark, start = cmd.kw[-1:], here
        if mark and (mark[0] == "(" or mark[0] in GROUPS):
            around.append(here)
        elif mark and mark[0] in CLOSERS:
            start = around.pop()   # where a redirect on the group runs its substitutions
            here = start if mark[0] == ")" else here
        for w in cmd.assigns + cmd.words + [w for _, _, w in cmd.redirs]:
            for sub in w.subs:
                _offered(sub, start, out)
        if not cmd.words or cmd.closed:
            continue
        words = [w.value for w in cmd.words]
        i = program_at(words, [lean(read.text[w.start:w.end]) for w in cmd.words])
        if i == len(words):
            continue
        if os.path.basename(words[i]) in ("cd", "pushd"):
            to = next((w for w in words[i + 1:] if w[:1] != "-"), "")
            if to and not re.search(r"[$`]", to):
                here = os.path.normpath(os.path.join(here, os.path.expanduser(to)))
            continue
        end = max([cmd.words[-1].end] + [w.end for _, _, w in cmd.redirs])
        out.append(Offer(words[i:], lean(read.text[cmd.words[i].start:end]), here))


# ---- the bound -----------------------------------------------------------------------------------------------------
# What the hook reads at all. Past one of these its checks take many seconds, so it refuses the command unread. Its checks
# take time by the square of a line, so the lines are summed so: one line may hold 8,000 characters. A `^\s*` walks a run of
# blank lines once from each of its line starts, so a run counts its line ends times its length: one may hold 2,800. Each word
# is looked up from the folder a `cd` entered, level by level, so the levels every `cd` names are counted against the words and
# the commands.
# In the order they are asked: the lines before what is read line by line. No real command of 325,000 came past two thirds
# of one (docs/hook-guard-gaps-redo-2026-12-24/output/bounds.txt).
BOUND = {"characters": 200_000, "line lengths squared, summed": 64_000_000, "blank runs, summed": 8_000_000,
         "substitutions opened": 800, "characters outside here-documents": 20_000, "separators": 1_000, "words": 2_000,
         "`cd` levels times words": 100_000}
BLANK_RUN_RE = re.compile(r"\s+")   # a run whole, its line ends counted after: `\s*\n\s*` takes the square of a run with none
OPENER_RE = re.compile(r"""(?<!<)<<(-?)[ \t]*((?:'[^'\n]*'|"[^"\n]*"|\\.|[^ \t\n;&|<>()'"\\`])+)""")   # any word: `'END-X'`, `\EOF`, `!`
QUOTES_RE = re.compile(r"""'([^']*)'|"([^"]*)"|\\(.)""")
MARK_RE = re.compile(r"\\.|\$'(?:[^'\\]|\\.)*'|\$\(|[()\"'`#]|" + OPENER_RE.pattern)
CD_RE = re.compile(r"\b(?:cd|pushd)\s+(?:-\S*\s+)*([^\s;&|()]+)")
TOKEN_RE = re.compile(r"""(?:[^\s;&|()'"\\]|\\.|'[^']*'|"(?:[^"\\]|\\.)*")+|[;&|()\n]""", re.S)


class _Held:
    """What earlier lines left open, outermost first: quotes, backticks, `(` and `$(`. A quote may close on a later line than
    the one it opened on. One pass over each line."""

    def __init__(self):
        self.open, self.tick = [], None   # tick: where the open backtick stands in `open`, found with no search

    def openers(self, line):
        """The here-documents `line` opens, as OPENER_RE's matches: none in a comment or a quote, bar inside a `$(` or a
        backtick there (`-m "$(cat <<'EOF'`)."""
        found, i, held = [], 0, self.open
        while True:
            if held[-1:] == ["'"]:
                i = line.find("'", i) + 1
                if not i:
                    return found
                held.pop()
            m = MARK_RE.search(line, i)
            if not m:
                return found
            mark, i, quoted = m[0], m.end(), held[-1:] == ['"']
            if mark == "`" and self.tick is not None:   # the pair closes, with whatever it left open
                del held[self.tick:]
                self.tick = None
            elif mark == '"' and quoted:
                held.pop()
            elif mark in ('"', "`"):
                self.tick = len(held) if mark == "`" else self.tick
                held.append(mark)
            elif mark == "$(":
                held.append("(")
            elif quoted:
                i = m.start() + (2 if mark[0] in "\\$" else 1)   # a `'`, a `#` or a `<<` is text here
            elif mark in ("'", "("):
                held.append(mark)
            elif mark == ")":
                del held[len(held) - (held[-1:] == ["("]):]
            elif mark == "#" and (m.start() == 0 or line[m.start() - 1] in " \t;&|()"):
                return found
            elif mark[0] == "<":
                found.append(m)


def outside(command):
    """(the text outside here-document bodies, the unquoted bodies, which the shell expands), for the bound alone. The hook's
    strip_heredocs drops the rest of the text after a `<<X` in a comment, in a quote or with no closing line; here such an
    opener opens nothing. Every opener of a line is followed, their bodies one after the other."""
    lines, kept, bodies, held, i = command.split("\n"), [], [], _Held(), 0
    last = {line: k for k, line in enumerate(lines)}   # where each line's text stands last
    tabbed = {line.lstrip("\t"): k for k, line in enumerate(lines)}   # and for a `<<-`, its leading tabs off
    while i < len(lines):
        kept.append(lines[i])
        i += 1
        for m in held.openers(lines[i - 1]):
            dash, word = m[1], QUOTES_RE.sub(lambda q: q[1] or q[2] or q[3] or "", m[2])
            quoted = word != m[2]
            if (tabbed if dash else last).get(word, -1) >= i:
                start = i
                while (lines[i].lstrip("\t") if dash else lines[i]) != word:
                    i += 1
                bodies += [] if quoted else lines[start:i]
                i += 1
                kept += ["", ""]   # a here-document counts two line ends: many on one line are slow
    return "\n".join(kept), "\n".join(bodies)


def levels(text):
    """The levels of the folders every `cd` in `text` names. Read twice, the larger counts: with the quotes off, for a `cd` inside a
    quoted script and one spelled `c\\d`; and by whole words, for a folder with a quoted blank."""
    whole, folder = 0, False
    for token in TOKEN_RE.findall(text):
        name = QUOTES_RE.sub(lambda q: q[1] or q[2] or q[3] or "", token)
        if folder and name[:1] != "-":
            whole, folder = whole + name.count("/") + 1, False
        elif not folder:
            folder = os.path.basename(name) in ("cd", "pushd")
    return max(whole, sum(f.count("/") + 1 for f in CD_RE.findall(re.sub(r"[\"'\\]", "", text))))


def squares(text):
    return sum(len(line) ** 2 for line in text.split("\n"))


def measures(command):
    """The sizes BOUND limits, as `(name, size)`, each counted only when asked for. A continued line counts as one line,
    bar in a here-document."""
    yield "characters", len(command)
    text, bodies = outside(command)
    joined = text.replace("\\\n", " ")
    yield "line lengths squared, summed", squares(command) - squares(text) + squares(joined)
    yield "blank runs, summed", sum(m[0].count("\n") * len(m[0]) for m in BLANK_RUN_RE.finditer(command))
    text = joined
    pairs = (text.count("`") + bodies.count("`")) // 2   # the hook reads an unquoted body's pairs one inside the other
    yield "substitutions opened", sum(command.count(c) for c in ("$(", "<(", ">(")) + pairs
    yield "characters outside here-documents", len(text)
    yield "separators", sum(text.count(c) for c in "|;&\n")
    words = len(text.split())
    yield "words", words
    yield "`cd` levels times words", (words + sum(text.count(c) for c in "|;&(")) * levels(text)


def over_bound(command):
    """The first size of `command` over its bound, as `name N > BOUND`, or None; each is compared before the next is counted."""
    return next((f"{name} {n:,} > {BOUND[name]:,}" for name, n in measures(command) if n > BOUND[name]), None)
