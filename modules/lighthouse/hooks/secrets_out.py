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

`gh` and wharf's `pr` (cr-s2-redo S3): a call that only reads passes (GH_READS, help, a plain `gh api` GET, a GraphQL
query, `pr`'s other verbs). A `gh` write passes only on repositories every enclosing scope owns, and only for the
verbs that act on one (GH_ACTS, `repo edit|sync`, `api repos/…`). Any other, one with --org, --user or --visibility,
and a GraphQL mutation are refused, and so are the REST forms of a fork, a transfer, a deploy key and the visibility.
Each repository the call names is judged: `-R`, a GitHub URL, `repos/<owner>/<name>`, the destination of `issue
transfer`. One that names none goes to GH_REPO, else to the checkout's `origin`, and there no shell is simulated: the
folder is the call's own, or that of one literal `cd ABS &&` in front, and the call is refused where it moves the
folder in any other way, runs under an option of `env`, or so much as mentions a variable that could redirect it
(GH_REPO passes as a plain assignment right in front of its `gh`). The refusal says to name the repository. GH_HOST in
the text, a command an option of `env` hides, a verb in a variable and a variable set to a repository flag are refused
with a repository named too. A checkout whose `gh` may pick another remote than `origin` needs all of its GitHub
remotes owned. `pr` reads `origin` alone (`restack` and `merge` its push addresses too). Past the budget a named repository is judged by the registry, and the folder
as for a push.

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
`rebase -x`), and one typed into a running Codex shell that a `cd` already moved. For `gh`: an alias or extension of
one word, a URL held in a variable, a flag in a variable glued behind another flag or a field (`--description=$V`), a
mutation a variable adds behind a typed query, a flag a command prints (`$(cat flags)`), a verb's own flag typed
before the verb, a remote on an SSH alias with a dot in it, a variable's name put together in pieces, a repository
flag that `for`, `read`, `set --`, `${x:=…}` or a function's arguments put into one or that stands in braces
(`{-R,x/y}`), a lone `env -`, `sudo` dropping one, a remote changed or a script sourced earlier in the call, the words
of a search. Accepted refusals of nothing: `gh` text that mentions one of those variables or `env -i`, where the
repository is not named, or GH_HOST at all; a list (`"${a[@]}"`) of harmless flags where it is not, or one or a
variable of them in a `gh api` read of another repository, a `gh api -X GET` that hands over fields there (they go in
its URL), a `--description "$D"` whose text says `--visibility`, a one-word text in `-R…` right behind a switch
(`--draft -t -Refactor`); a heredoc that mentions one, fed to a command behind such an option of `env`; `pbcopy` in a
case pattern written `(pbcopy)` or anywhere but last among its alternatives (`pbcopy|x)`), first in an extglob
(`!(pbcopy)`), as a word after an unquoted `${x:+(…)}`, a listed tool's path right after a `<(…)`, and one in a
heredoc whose delimiter is not a plain name (`<<'END OF FILE'`). Text this reader cannot read whole, whose command
word is a `$…` it cannot tell, or that hands a listed tool a list (`"$@"`, `"${a[@]}"`), a variable set to its sending
flag or that flag in a `${x:+…}`, passes, and is counted (`out?`) where it names a listed tool.
"""
import contextlib
import os
import re
import shlex
import subprocess
import time
from pathlib import Path
from urllib.parse import unquote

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
GH_ACTS = frozenset({"pr", "issue", "run", "workflow", "release", "label", "cache", "secret", "variable", "ruleset"})
GH_NAMED = GH_ACTS | {"repo", "gist", "project", "codespace", "cs", "org", "extension", "ext", "auth", "config", "alias", "ssh-key",
                      "gpg-key", "discussion", "skill", "agent-task"}   # a refusal names their second word too
GH_READS = frozenset({"view", "list", "ls", "status", "diff", "checks", "watch", "download", "clone", "search", "get", "check",
                      "verify", "verify-asset", "field-list", "item-list", "read-file", "read-dir", "token",
                      "preview", "show", "browse", "trusted-root", "prompter"})
GH_TOP_READS = frozenset({"help", "version", "completion", "status", "search", "browse", "licenses"})
GH_GROUPS = frozenset({"artifact", "autolink", "deploy-key", "gitignore", "license", "subscription"})   # `gh repo deploy-key list`
# the short switches that take no value, as `gh help reference` lists them: only behind these is `R` a flag (`-sR x`; not
# `-lRelease`)
GH_SWITCHES = {"cache delete": "a", "issue comment": "ew", "issue create": "ew", "issue develop": "cl", "label clone": "f",
               "label create": "f", "pr checkout": "f", "pr close": "d", "pr comment": "ew", "pr create": "defw",
               "pr merge": "dmrs", "pr revert": "d", "pr review": "acr", "release create": "dp", "release delete": "y",
               "release delete-asset": "y", "run rerun": "d"}
GH_ALIASES = {"new": "create", "co": "checkout"}
# a flag that names where a call goes, in what a variable of it holds or in a `${x:--R y}`: a repository's, or for
# `secret` and `variable` an owner's too
GH_FRONT = r"(?:^|[\s'\"+=(]|\$\{\w+(?:\[[^\]]*\])?:?[-+=?])"
GH_HELD = re.compile(GH_FRONT + r"(?:-[a-z]*R|--(?:branch-|issue-)?repo(?![\w-]))")
GH_OWNER = re.compile(GH_FRONT + r"(?:--(?:org|user)(?![\w-])|-[ou])")
# the same for `gh api`: what makes a call send
GH_FIELDS = re.compile(GH_FRONT + r"(?:-i*[XfF]|--(?:method|field|raw-field|input)(?![\w-]))")
# what is set to a name or to one place of its list (`A[0]=`), by the text behind it: a list, or a word whose quotes may hold an escaped one
GH_SET = r"""(?<!\w)%s(?:\[[^\]\s]{0,64}\])?\+?=(\((?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^)'"\\])*\)?|(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s;&|'"\\])*)"""
GH_AWAY = {"gh repo edit": re.compile(GH_FRONT + r"--visibility(?![\w-])"),   # refused typed out, on the scope's own too
           "gh api": re.compile(GH_FRONT + r"--hostname(?![\w-])")}
GH_NAMES = re.compile(r"\$\{?#?(\w+)")   # each variable a word names: `$R`, `${R:-}`, `${A[@]:0}`
# in the REST paths under a repository: the forms of `gh repo fork`, of a new repository from it, a transfer and
# `gh repo deploy-key add`
API_AWAY = frozenset({"forks", "transfer", "generate", "keys"})
GH_TEXT = frozenset({"-b", "--body", "-t", "--title", "-n", "--notes", "--subject", "--description", "-h",
                     "--homepage"})   # a URL there is text
GH_URL = re.compile(r"^(?:https?:/.*/(?:pull|issues|discussions)/|(?:https?:/+)?(?:[\w-]+\.)*github\.com/)", re.I)   # of a word with no blank
# what takes a value in `gh repo edit` and `gh repo sync`: any other plain word there is the repository
GH_REPO_VALUES = frozenset({"-d", "--description", "-h", "--homepage", "--default-branch", "--add-topic", "--remove-topic",
                            "--squash-merge-commit-message", "-b", "--branch", "-s", "--source"})
API_SHORT = {"X": "--method", "f": "--raw-field", "F": "--field", "H": "--header", "q": "--jq", "t": "--template", "p": "--preview"}
API_VALUES = frozenset(API_SHORT.values()) | {"--cache", "--hostname", "--input"}
API_OPEN = re.compile(r"^(?:-i*[%s]|%s)$" % ("".join(API_SHORT), "|".join(sorted(API_VALUES))))   # its value is the next word
# strings and comments; an unclosed one is matched too, or a run of them costs a rescan at every quote
GQL_TEXT = re.compile(r'"""(?:\\"""|(?!""")[\s\S])*("""|\Z)|"(?:\\.|[^"\\\n])*("?)|#[^\n\r]*')
PR_PUSHES = ("pr restack", "pr merge")
PR_WRITES = frozenset({"ready", "merge", "hold", "ask-ci", "restack", "rerun", "close", "rerun-red", "stuck"})
CD_AND = re.compile(r"""^(?:[ \t]*(?:#[^\n]*)?\n)*[ \t]*cd[ \t]+('[^']*'|"[^"]*"|[^\s'";&|]+)[ \t]+&&(?![&|;])""")
GIT_NAMES = re.compile(r"(?<!\w)(?:GIT_(?:(?:DIR|COMMON_DIR|WORK_TREE)(?!\w)|CONFIG)|(?:XDG_CONFIG_)?HOME\+?=)")   # in text: what may point git elsewhere
# `env` takes no option behind an assignment, so only what stands right after it counts; `env - x` and `env -> x` are prose
ENV_OPTION = re.compile(r"""(?<![\w.-])env[ \t]+['"\\]?-(?=-?\w)""")
# the options of `env` S1's reader follows, or may drop alone; behind any other (`-S'gh …'`, `-iC x gh …`, `-P /bin gh …`)
# it loses the command
ENV_SHOWN = re.compile(r"^-(?:[iv0]*(?:[uC].+)?|-(?:ignore-environment|null|debug|list-signal-handling|help|version)|"
                       r"-(?:unset|chdir|argv0)=.*|-(?:ignore|default|block)-signal(?:=.*)?)$", re.S)
ENV_GLUED = re.compile(r"^(?:-[iv0]*[A-Za-z]|--[\w-]+)=?")   # what stands in front of a value in the same word
SUDO_VALUE = re.compile(r"^(?:-[^ugChprtUDRT-]*[ugChprtUDRT]|--(?:user|group|host|prompt|role|type|other-user|close-from|"
                        r"chroot|command-timeout|chdir))$")   # its value is the next word
SUDO_FOLDER = re.compile(r"^(?:-[^ugChprtUDRT-]*D|--chdir(?:=|$))")
GH_WORD = re.compile(r"(?<![\w.-])(gh|pr)['\"]?\s")
GH_DEFAULT = r"(?<=[-=/])(?:gh|pr)\}|"   # `${GH:-gh}`
GH_FLAGS = r"(?:-\S+\s+(?:[^\s-]\S*\s+)?){0,4}"   # in front of the verb: `gh -R x/y issue …`
GH_SEEN = re.compile(GH_DEFAULT + r"(?<![\w./-])gh\s+" + GH_FLAGS + r"[a-z]|(?<![\w-])pr\s+(?:%s)(?![\w-])" % "|".join(sorted(PR_WRITES)))
# the same where a call beside it was read: a verb that writes alone
GH_SENDS = re.compile(GH_DEFAULT + r"(?<![\w./-])gh\s+" + GH_FLAGS + r"(?:api\s[^\n;|&]*?\s-(?:[XfF]|-(?:method|field|raw-field|input))|(?!(?:api|%s)\s)[a-z-]+\s+"
                      r"(?!(?:%s)(?![\w-]))[a-z])|(?<![\w-])pr\s+(?:%s)(?![\w-])" % tuple(
                          "|".join(sorted(x)) for x in (GH_TOP_READS, GH_READS, PR_WRITES)))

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

GH_FORM = ("⛔ `{what}` ({why}): this session is inside confidential scope `{scope}`. Nothing was sent. For the scope's own "
           "repository, {tip}. For another repo, write a brief and run `pickup seed --from {scope} --repo <open repo> "
           "--file <brief> <topic>`; leave anything else for {owner}.")
GH_TIPS = {"gh": "name it (`-R <owner>/<repo>`; for `gh api`, `repos/<owner>/<repo>/…`), typed out, or run the call by itself "
                 "in its checkout (the only way where the registry gives it no `github` name)", "verb": "type the verb out",
           "repo": "name it as an argument, typed out (`{what} <owner>/<repo> …`; it takes no `-R`), or run the call by itself in "
                   "its checkout", "unset": "start the session without it", "pr": "run it by itself in its checkout, or behind one `cd <absolute-path> &&`",
           "text": "take that out of the call; a text that only mentions it goes in a file (`--body-file`) that another call writes",
           "graphql": "use the REST form `gh api repos/<owner>/<repo>/…`: a mutation names no repository that can be read"}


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


def _leads(g, words, cwd, wall):
    """Do WORDS, all in front of another, only wrap the command it starts (`command --`), so it is no argument of theirs?"""
    return not any(w != "--" for w in g._unwrap_cmd(words, cwd, wall)[0])


def _env_hides(g, words, cwd, wall, fed=""):
    """The `gh` or `pr` that an option of the `env` WORDS run hides from S1's reader, "" where an option hides none, or
    None without one. FED is what the command reads by a heredoc. `env`'s own words alone are walked: the `-a` of the
    command behind them is not its."""
    got = None
    for _ in range(2 * DEPTH):   # one `env` runs another
        k = next((k for k, w in enumerate(words) if os.path.basename(w) == "env"), None)
        if k is None or not _leads(g, words[:k], cwd, wall):
            break
        rest = words[:k:-1]   # the next word last
        while rest and rest[-1].startswith("-") and rest[-1] != "--":
            w, got = rest.pop(), ""
            flag, eq, value = w.partition("=")
            if flag == "--split-string" or w == "-S":   # S1's reader puts the words in place, and so more options
                text = value if eq else rest.pop() if rest else ""
                try:
                    split = shlex.split(text)
                except ValueError:
                    split = text.split()
                rest += split[::-1]
            elif w in ("-C", "-u", "--chdir", "--unset"):
                del rest[-1:]
            elif not ENV_SHOWN.match(w):
                found = GH_WORD.search(" ".join([*(ENV_GLUED.sub("", x) for x in (w, *rest[::-1])), fed]))
                return found.group(1) if found else got
        words = [w for w in rest[::-1] if w != "--"]
    return got


def _sudo_shown(g, words, cwd, wall):
    """(WORDS without the options of the `sudo` that runs them, whether one names a folder): S1's reader takes the value of
    `-D x`, `-nu x` or `--user x` for the command, and drops the folder of `--chdir=x`."""
    words, moved, k = list(words), False, -1
    for _ in range(2 * DEPTH):   # one `sudo` runs another
        k = next((n for n in range(k + 1, len(words)) if os.path.basename(words[n]) == "sudo"), None)
        if k is None or not _leads(g, words[:k], cwd, wall):   # another command's argument
            break
        i = k + 1
        while i < len(words) and words[i].startswith("-"):
            moved = moved or bool(SUDO_FOLDER.match(words[i]))
            i += 2 if SUDO_VALUE.match(words[i]) else 1
        del words[k + 1:i]
    return words, moved


def commands(g, cmd, cwd, depth=0, known=None, moves=None, late=None, hides=None):
    """([(words, folder, assignments)], whether all of it was read) for every simple command `cmd` runs: the words
    from the command's own on, wrappers, keywords and redirections gone; the folder a `cd`, a subshell or `env -C`
    leaves it in. A shell's -c code, heredoc or here-string, an eval, a trap and a substitution are read as commands too.
    KNOWN is what the shell around it had set. MOVES, a list, takes the word of each folder change met, and LATE, a list,
    how many commands stand in front of the first separator that is no `&&` or `|`. HIDES, a list, takes each `gh` or
    `pr` an option of `env` keeps out of what is returned, and "" for an option that keeps none."""
    pre, known = _Text(cmd), dict(known or {})
    out, whole = [], pre.whole
    wall = g.Rules([], None, g.FENCE_CANDIDATE, g.FENCE_HARMLESS, fence=True)   # no folder: the readers' shape alone

    def said(word):   # the word as typed
        return HELD.sub(lambda m: pre.held[int(m.group(1))][1], word)

    def nest(code, at):
        nonlocal whole
        got, read = commands(g, code, at, depth + 1, known, moves, hides=hides) if depth < DEPTH else ([], False)
        out.extend(got)
        whole = whole and read
    try:
        segs = list(segments_with_seps(pre.text, joined=True))
    except ValueError:
        return [], False
    shells, pushed, data, before = [], [], "", []
    for k, (seg, sep) in enumerate(segs):
        if k and late is not None and not late and sep not in ("", "&&", "|", "&&;", "|;"):
            late.append(len(out))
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
        plain, away = _sudo_shown(g, plain, cwd, wall)
        if hides is not None:
            held = [(HELD.fullmatch(w), w) for w in fed]
            hides.append(_env_hides(g, [said(w) for w in plain], cwd, wall, " ".join(
                pre.held[int(m.group(1))][0] if m else w for m, w in held)))
        words, at = g._unwrap_cmd(plain, cwd, wall)[:2]
        while words[:1] == ["--"]:   # `command -- cd x`
            words, at = g._unwrap_cmd(words[1:], at, wall)[:2]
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
        if moves is not None and (moved or away or verb == "chdir" or verb == "builtin" and rest[rest[:1] == ["--"]:][:1] in (
                ["cd"], ["pushd"], ["popd"])):
            moves.append(verb)
        if moved:
            cwd = to
            continue
        env = {n: said(v) for n, v in _assignments(plain, words[0]).items()}
        out.append((run, at, env))
        if verb == "eval":
            nest(" ".join(rest[rest[:1] == ["--"]:]), at)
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


def _cd_path(word):
    """The folder a literal `cd WORD` enters, or None: the shell folds a `..` by the text, git by the disk."""
    path = _operand(word, allow_quoted=True) or ""
    return path if os.path.isabs(path) and ".." not in path.split("/") else None


def _selector(tokens):
    """(the one literal selector in front of `push`, ("cd"|"folder"|"git_dir", its path) or None; the index past `push`), or
    None for words that are not `[cd ABS && | GIT_DIR=PATH] git [-C PATH | --git-dir PATH | --git-dir=PATH] push`."""
    found, i = [], 0
    if tokens[0] == "cd" and tokens[2:3] == ["&&"]:
        found, i = [("cd", _cd_path(tokens[1]))], 3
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


def _deadline(g):
    """When this rule's probes must end."""
    b = g.budget()
    end = time.monotonic() + b * PROBE_SHARE
    return end if g.STARTED is None else min(end, g.STARTED + b * PROBE_END)   # None: imported, with no parent counting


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
    deadline = _deadline(g)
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


def _gh_repo(raw, tail=False):
    """The GitHub address of a repository as `gh` takes one (`owner/name`, `host/owner/name`, an address), or with TAIL of
    a page under it; None where it cannot be read, or is on another host."""
    raw = re.split("[?#]", raw, maxsplit=1)[0] if tail else raw
    if ":" in raw:
        parsed = _network_url(raw)
        host, parts = (parsed[1], parsed[2].split("/")) if parsed else ("", [])
    else:
        parts = raw.split("/")
        host = "github.com" if len(parts) == 2 and not tail else parts.pop(0)
    if not host.isascii() or not GITHUB.match(host) or len(parts) < 2 or len(parts) > 2 and not tail or {".", ".."} & set(parts):
        return None
    url = "https://github.com/%s/%s" % tuple(parts[:2])
    return url if _github(url) else None


def _gql_reads(text):
    """Whether a GraphQL document, as typed, holds queries alone. One in a variable or a file cannot be told."""
    left = GQL_TEXT.sub(lambda m: '"' if "" in m.groups() else " ", text)   # a quote stands for what never closed
    return bool(re.match(r"\s*(?:\{|(?:query|fragment)\b)", left)) and '"' not in left and not re.search(
        r"\b(?:mutation|subscription)\b", left)


def _gh_api(args):
    """_gh() for `gh api ARGS`. A GET that hands over fields is no plain one."""
    given, ends, i = [], [], 0
    while i < len(args):
        w, i = args[i], i + 1
        short = None if w.startswith("--") else re.match(r"^-i*([XfFHqtp])=?(.*)$", w, re.S)
        if w == "--":
            ends, i = ends + args[i:], len(args)
            continue
        if short:
            flag, value, more = API_SHORT[short.group(1)], short.group(2), not short.group(2)
        elif w.startswith("--"):
            flag, eq, value = w.partition("=")
            more = flag in API_VALUES and not eq
        elif LIST.match(w):   # it may hold any flag, and is read as a body
            flag, value, more = "--input", w, False
        else:
            ends += [] if w.startswith("-") else [w]
            continue
        if more:
            value, i = "".join(args[i:i + 1]), i + 1
        given.append((flag, value))
    if len(ends) > 1:   # `gh api $FLAGS repos/…`, `$(…)`: what is no endpoint may send
        given += [("--input", w) for w in ends if w[:1] in "$`"]
        ends = [w for w in ends if w[:1] not in "$`"]
    fields = [v for f, v in given if f in ("--field", "--raw-field")]
    sends = bool(fields) or any(f == "--input" for f, _ in given)
    method = ([v for f, v in given if f == "--method"] or ["POST" if sends else "GET"])[-1].upper()
    away = any(f == "--hostname" and not (v.isascii() and GITHUB.match(v)) for f, v in given)
    path = re.match(r"^(?:https://api\.github\.com(?=/))?/?([^?#]*)", ends[0] if len(ends) == 1 else "", re.I).group(1)
    if path.rstrip("/").lower() == "graphql":
        queries = [v[len("query="):] for v in fields if v.startswith("query=")]
        reads = len(queries) == 1 and _gql_reads(queries[0]) and not away and not any(f == "--input" for f, _ in given)
        return None if reads else ("gh api graphql", None, "graphql")
    if method in ("GET", "HEAD") and not sends and not any(
            f == "--header" and v.strip().lower().startswith("x-http-method-override") for f, v in given):
        return None
    parts = path.split("/")
    if not away and (not ends or _unread(parts[0])):   # `"$API/issues"`, `"$@"`
        return "gh api", [None], ""
    if away or len(parts) < 3 or parts[0] != "repos" or any(
            s in (".", "..") for p in parts for s in re.split(r"[/\\]", unquote(p))):
        return "gh api", None, ""
    under = [unquote(p).lower() for p in parts[3:] if p]
    if under[:1] and under[0] in API_AWAY or not under and (any(f == "--input" for f, _ in given) or any(
            "$" in k or k.lower() in ("visibility", "private") for k in (v.partition("=")[0] for v in fields))):
        return "gh api " + "/".join(under[:1] or ["visibility"]), None, ""
    if parts[1:3] in (["{owner}", "{repo}"], [":owner", ":repo"]):
        return "gh api", [], "env"
    return "gh api", [_gh_repo("/".join(parts[1:3]))], ""


def _texts(what):
    """The flags of the call WHAT (`gh pr close`) whose value is text."""
    _, sub, act = (what.split() + ["", ""])[:3]
    return GH_TEXT | ({"-c", "--comment"} if act in ("close", "reopen") else {"-d", "-s", "--source"} if sub == "repo" else
                      {"-d"} if sub == "label" else set())


def _values(args, texts):
    """The places in ARGS that hold the value of a flag of TEXTS. One that looks like a flag is none where that flag may
    itself be the value of the one before it (`--label -b -R x/y`); a text with a blank in it (`--draft -b '- item'`) is one."""
    found, i, waits = set(), 0, False
    while i < len(args):
        if args[i] in texts and not (waits and re.match(r"-\S*$", "".join(args[i + 1:i + 2]))):
            found.add(i + 1)
            i, waits = i + 2, False
            continue
        i, waits = i + 1, args[i].startswith("-") and "=" not in args[i]
    return found


def _gh(args):
    """(what it is called, [each repository it names, as an address, or None for one that cannot be read], where it goes
    when it names none: "env" for GH_REPO and then the folder, "folder", or "") for a `gh` call that writes. None in
    place of the list where no repository could make it pass; None for a call that only reads."""
    if args[-1:] in (["-h"], ["--help"]) and not any(w.startswith("-") for w in args[:-1]):
        return None
    verb, i = [], 0
    while i < len(args) and len(verb) < 2 and verb != ["api"]:
        verb += [] if args[i].startswith("-") else [args[i]]
        i += 2 if args[i] in ("-R", "--repo") else 1
    if verb == ["api"]:
        return _gh_api(args[i:])
    if verb[:1] and verb[0] in GH_TOP_READS:
        return None
    if any(map(_unread, verb)):
        return "gh", [], "verb"
    if verb[:1] == ["co"]:   # `gh`'s own alias
        k = args.index("co")
        return _gh([*args[:k], "pr", "checkout", *args[k + 1:]])
    if verb[:1] == ["copilot"]:   # its prompt may come glued to a flag or by a pipe
        return "gh copilot", None, ""
    if len(verb) < 2:
        return None
    (sub, act), rest = verb, args[i:]
    while act in GH_GROUPS and rest[:1] and rest[0].startswith(("-R", "--repo")):
        rest = rest[1 if rest[0] not in ("-R", "--repo") else 2:]
    deep = act in GH_GROUPS and bool(rest)
    # by its words alone: the second of a one-word command is the user's text
    what = "gh %s %s" % (sub, act) if sub in GH_NAMED and re.match("^[a-z-]+$", act) else "gh " + sub
    texts = _texts(what)
    values = _values(args, texts)
    flags = {w.partition("=")[0] for k, w in enumerate(args) if k not in values}
    shows = {"set-default": r"(?:-v|--view)", "develop": r"(?:-l|--list)"}.get(act)   # not `--list=false`
    if (rest[0] if deep else act) in GH_READS and verb != ["label", "clone"] or shows and any(
            re.match(shows + r"(?:=(?:1|[tT]|true|TRUE|True)?)?$", w) for k, w in enumerate(args) if k not in values):
        return None
    if "--visibility" in flags:
        return what + " --visibility", None, ""
    on_repo = verb in (["repo", "edit"], ["repo", "sync"])
    if not on_repo and sub not in GH_ACTS or flags & {"--org", "--user"} or (
            sub in ("secret", "variable") and any(re.match("^-[ou]", w) for w in flags)):
        return what, None, ""
    named, others, plain = [], [], []
    # `gh issue develop -i`, deprecated, still sets `-R`
    flag_r = re.compile("^-[%s]*%s=?(.*)$" % (GH_SWITCHES.get("%s %s" % (sub, GH_ALIASES.get(act, act)), "R"),
                                              "[Ri]" if act == "develop" else "R"), re.S)
    for k, w in enumerate(args):
        before, after = args[k - 1] if k else "", "".join(args[k + 1:k + 2])
        if k in values:
            continue
        flag, eq, value = w.partition("=") if w.startswith("--") else (before, "", w)
        short = None if w.startswith("--") else flag_r.match(w)
        if short or w.startswith("--") and flag in ("--repo", "--branch-repo", "--issue-repo"):
            (others if flag == "--branch-repo" and not short else named).append(
                _gh_repo((short.group(1) if short else value if eq else "") or after))
        elif not (eq and flag in texts) and verb != ["label", "clone"]:
            # wherever it stands, since its flag may take none, and in a list (`--blocked-by "1, https://…"`)
            others += [_gh_repo(u, tail=True) for u in map(str.strip, value.split(",")) if not re.search(r"\s", u) and GH_URL.match(u)]
        if k >= i and not w.startswith("-") and before not in ("-R", "--repo"):
            plain.append((w, k))
    if on_repo:
        given = _values(args, GH_REPO_VALUES)
        own = [_gh_repo(w) for w, k in plain if k not in given]
        return what, named + others + own, "" if own else "folder"
    if act == "transfer":
        others.append(_gh_repo(plain[1][0]) if len(plain) > 1 else None)
    # only a URL right after the verb is surely the call's own target
    lead = "".join(rest[deep:deep + 1]).strip() if sub in ("pr", "issue") else ""
    if re.match("https?:/", lead, re.I) and (re.search(r"\s", lead) or not GH_URL.match(lead)):
        others.append(None)
    return what, named + others, "" if named or GH_URL.match(lead) else "env"


def _pr(args):
    """_gh() for wharf's `pr`, which writes to the repository of the checkout's `origin`."""
    verb = "".join(args[:1])
    if _unread(verb):
        return "pr", [], "verb"
    writes = verb in PR_WRITES or verb == "carried" and any(w.startswith(("--launched-via", "--landed-via")) for w in args)
    return ("pr " + verb, [], "folder") if writes else None


def _remotes(g, what, folder, pwd, deadline):
    """[(address, the checkout's common git dir for `origin`, else None)] the write WHAT (`gh pr create`) from FOLDER may
    go to, or None. `gh` takes the remote its own setting names, else upstream, github, origin, or another on GitHub: only
    where that is `origin` for sure is it judged alone. `gh variable` and `gh secret` do not read that setting. Wharf's
    `pr restack` and `pr merge` may push, so `origin`'s push addresses count there too. [] for `pr` where there is no
    remote: it then stays in the checkout."""
    def fetch(name):
        raw = None if _torn(rows, ("remote.%s.url" % name,)) else _git(
            g, folder, None, "remote", "get-url", "--", name, deadline=deadline, pwd=pwd)
        return raw[:-1] if raw and raw.endswith("\n") and "\n" not in raw[:-1] else None

    home = _common_dir(g, folder, None, deadline=deadline, pwd=pwd)
    rows = _config(g, folder, None, deadline=deadline, pwd=pwd) if home is not None else None
    origin = fetch("origin") if rows is not None else None
    if origin is None:
        return [] if rows is not None and what.startswith("pr ") and not any(
            k.startswith("remote.") and k.endswith((".url", ".pushurl")) for k, _ in rows) else None
    of = {end: {k[len("remote."):-len(end)]: v for k, v in rows if k.startswith("remote.") and k.endswith(end)}
          for end in (".url", ".pushurl", ".gh-resolved")}
    names, chosen, parsed = {*of[".url"], *of[".pushurl"]} - {"origin"}, of[".gh-resolved"], _network_url(origin)
    found, chose = [(origin, home)], chosen == {"origin": "base"}
    if what in PR_PUSHES:
        pushes = _addresses(g, folder, None, "origin", rows, deadline=deadline, pwd=pwd)
        return pushes and found + [(u, home) for u in pushes]
    if what.startswith("pr ") or parsed and GITHUB.match(parsed[1]) and (
            chose and what.split()[1] not in ("secret", "variable") or (chose or not chosen) and not any(
                n.lower() in ("upstream", "github", "origin") for n in names)):
        return found
    urls = [fetch(n) if n in of[".url"] else "" for n in sorted(names)]
    for n, url in zip(sorted(names), urls[:]):   # `gh` takes the push address where the other names no repository
        if url is not None and "github.com" not in url.lower():
            urls += _addresses(g, folder, None, n, rows, deadline=deadline, pwd=pwd) or [None]
    slugs = [_gh_repo(v) for v in chosen.values() if v not in ("base", "other", "false", "")]
    if None in urls + slugs:
        return None
    # `gh` reads an address over http or git too; one on GitHub that does not read is nobody's, never left out
    urls = [re.sub(r"^(?:http|git|git\+https)://", "https://", u, flags=re.I) for u in urls]
    return found + [(u, None) for u in urls if _github(u) or "github.com" in u.lower()] + [(u, None) for u in slugs]


def _holds(what, args, cmd, unnamed=False, flag=None):
    """Does a variable or a list among ARGS of the call WHAT hold, as CMD sets it, a flag that names where it goes, or for
    `gh api` one that makes it send, or one that FLAG matches, behind any word? Or may a list where the call's target is UNNAMED? What a command prints into a
    variable is not told."""
    if unnamed and any(LIST.match(w) for w in args):
        return True
    api, owner, texts = what == "gh api", what.split()[1:2] in (["secret"], ["variable"]), _texts(what)
    values = _values(args, texts)
    found = [w for k, w in enumerate(args) if w.startswith("$") and not w.startswith("$(") and (
        flag or k == 0 or not (API_OPEN.match(args[k - 1]) if api else k in values))]

    def held(text):
        if flag:
            return flag.search(text)
        return GH_FIELDS.search(text) if api else GH_HELD.search(text) or owner and GH_OWNER.search(text)

    found = [_plain(w) for w in found]
    if any(w.startswith("${!") or held(w) for w in found):   # `${!name}`, `${x:+-R y}`
        return True
    names, seen = [name for w in found for name in GH_NAMES.findall(w)], set()
    while names:   # and the variables their values name
        name = names.pop()
        if name in seen:
            continue
        seen.add(name)
        for value in re.findall(GH_SET % name, cmd) + re.findall(GH_SET % name, re.sub(r'\\(["$`])', r"\1", cmd)):   # and in `bash -c "…"`
            value = _plain(value)   # a flag inside `repos/$(… | cut -f2)/pulls` is that command's own
            if held(value):
                return True
            names += GH_NAMES.findall(value)
    return False


def _check_calls(g, cmd, cwd, inner, whole, moves, late, runs, calls, hides):
    """Judge each `gh` and `pr` call -> (the tool, reason, scope), or None three times."""
    lead = CD_AND.match(cmd)
    path = _cd_path(lead.group(1)) if lead else None
    option = "" in hides or ENV_OPTION.search(cmd)
    moved = option or GIT_NAMES.search(cmd)
    inherited = next((k for k in (*INHERITED_GIT, "GIT_CONFIG") if k in os.environ), None)
    first, deadline, common, read = inner[0][0], _deadline(g), {}, {}
    repos, scopes = g._registry()
    projects = None if g.TEXT_ONLY else g._path_key("projects", Path.home() / "projects")

    def form(why, scope=first, tip=None):
        tip = GH_TIPS[tip or ("repo" if what in ("gh repo edit", "gh repo sync") else tool)].replace("{what}", what)
        return tool, GH_FORM.format(what=what, why=why, tip=tip, scope=scope, owner=g.OWNER), scope

    def foreign(found):
        """The refusal where a scope does not own one of the addresses FOUND, or None."""
        for scope, _ in inner:
            if not all(_owns(g, scope, url, home, repos, scopes, projects, common, deadline) for url, home in found):
                if any(home for _, home in found) and time.monotonic() >= deadline:
                    return form(UNREADABLE, scope)
                return tool, REASON.format(what=what, scope=scope, owner=g.OWNER), scope
        return None

    def folder(at):
        """The refusal of a write to the repository of the checkout the call, the command numbered AT, runs in, or None."""
        if not whole or len(moves) != (path is not None):
            return form("folder change in the call, or text that cannot be read")
        if moved:
            return form("an option of `env`, a GIT_ variable or another HOME may point it at another checkout",
                        tip="text" if tool == "pr" and "" not in hides else None)
        if inherited:
            return form("this session's own environment holds %s" % inherited, tip=None if tool == "gh" else "unset")
        if g.TEXT_ONLY:
            away = next((s for s, dirs in inner if not g._within(cwd, dirs)), None)
            return form("past the hook budget; try once more", away or first) if away or path else None
        folders = [(path, os.path.normpath(path)) if path else (cwd, None)]
        if path and late and at >= late[0]:
            folders.append((cwd, None))
        for k, where in enumerate(folders):
            if (what, where) not in read:
                read[what, where] = _remotes(g, what, *where, deadline)
            why = form(UNREADABLE) if read[what, where] is None else foreign(read[what, where])
            if why:
                return form("it may run where the `cd` in front failed", why[2]) if k else why
        return None

    if any(hides):
        tool = what = next(filter(None, hides))
        return form("an option of `env` hides the command from this guard: type it without", tip="text")
    for tool, args, env, at in calls:
        call = _gh(args) if tool == "gh" else _pr(args)
        if call is None:
            what = "gh api"
            if tool == "gh" and args[:1] == ["api"] and _holds(what, args, cmd):
                return form("a variable that holds its method or fields")
            continue
        what, named, falls = call
        if falls == "verb":
            return form("its verb in a variable or a list", tip="verb")
        if falls == "graphql":
            return form("GraphQL that is not a query typed out", tip="graphql")
        if named is None:
            return tool, REASON.format(what=what, scope=first, owner=g.OWNER), first
        if tool == "gh" and "GH_HOST" in cmd:
            return form("GH_HOST may send it to another host", tip="text")
        if tool == "gh" and not GITHUB.match(os.environ.get("GH_HOST") or "github.com"):
            return form("this session's own environment holds a GH_HOST that is not github.com", tip="unset")
        if tool == "gh" and args[:1] != ["api"] and _holds(what, args, cmd, falls):
            return form("a variable or a list that may hold a flag naming where it goes")
        if what in GH_AWAY and _holds(what, args, cmd, flag=GH_AWAY[what]):
            return form("a variable that holds `--visibility` or `--hostname`")
        if falls == "env":
            fronts = sum("GH_REPO" in e for _, _, e in runs)
            if "GH_REPO" in cmd and ("GH_REPO" not in env or cmd.count("GH_REPO") != fronts):
                return form("GH_REPO in the call, not as one plain assignment in front of `gh`")
            repo = env.get("GH_REPO", os.environ.get("GH_REPO", ""))
            if repo and option:
                return form("an option of `env` may take GH_REPO away")
            if repo:
                named, falls = named + [_gh_repo(repo)], ""
        if None in named:
            return form("a repository this guard cannot read, or on another host")
        why = foreign([(url, None) for url in named]) or (folder(at) if falls else None)
        if why:
            return why
    return None, None, None


def judge(g, cmd, cwd, inner):
    """(kind, the listed tool, the refusal, the scope) for a Bash command of a session inside the scopes `inner`,
    [(name, folders)]: "out" with its refusal, "out?" with none for text that names a tool and could not be read
    whole, or None four times."""
    moves, late, hides = [], [], []
    runs, whole = commands(g, cmd, cwd, moves=moves, late=late, hides=hides)
    candidates, calls = [], []
    for at, (words, _, env) in enumerate(runs):
        word, args = tool_of(g, words)
        tool = os.path.basename(word)
        what = TOOLS[tool](args) if tool in TOOLS else None
        if what:
            return "out", tool, REASON.format(what=what, scope=inner[0][0], owner=g.OWNER), inner[0][0]
        if tool == "git" and _push_candidate(args):
            candidates.append(args)
        elif tool in {"gh", "pr"}:
            calls.append((tool, args, env, at))
        whole = whole and "$" not in os.path.basename(_bare(word))   # a tool this reader cannot tell
    if candidates:
        try:
            why, scope = _check_push(g, cmd, cwd, inner, whole, candidates)
        except Exception:   # cq: broad-except a parse or probe error must deny, never fail open past judge()
            why, scope = PUSH_FORM.format(why=UNREADABLE, scope=inner[0][0], owner=g.OWNER), inner[0][0]
        if why:
            return "out", "git push", why, scope
        return None, None, None, None   # a push that may go is the whole call: no `gh` beside it
    if calls or any(hides):
        text = cmd.replace("\\\n", "")   # as the shell joins its lines
        try:
            tool, why, scope = _check_calls(g, text, cwd, inner, whole, moves, late, runs, calls, hides)
        except Exception:   # cq: broad-except a parse or probe error must deny, never fail open past judge()
            tool = calls[0][0] if calls else next(filter(None, hides))
            why, scope = GH_FORM.format(what=tool, why=UNREADABLE, tip=GH_TIPS[tool], scope=inner[0][0], owner=g.OWNER), inner[0][0]
        if why:
            return "out", tool, why, scope
    named = None if whole else NAMED.search(DEFAULT.sub(" ", cmd))
    if named:
        return "out?", named.group(1), None, inner[0][0]
    if not whole and PUSHES.search(cmd):
        return "out?", "git push", None, inner[0][0]
    seen = None if whole else (GH_SENDS if calls else GH_SEEN).search(cmd)
    if seen:
        return "out?", seen.group()[:2], None, inner[0][0]
    return None, None, None, None
