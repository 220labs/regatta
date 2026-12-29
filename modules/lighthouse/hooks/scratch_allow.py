#!/usr/bin/env python3
"""PreToolUse: approve scratch file work or this session's saved tool-output reads.

Only an affirmative proof emits an allow; errors and anything outside a small grammar emit
nothing, and the call goes to the normal permission check. It never denies: deny rules and
parallel deny hooks still win (https://code.claude.com/docs/en/hooks#pretooluse-decision-control).

The grammar is read from the raw text, by this file's own lexer, because the Bash tool runs
zsh here and a lenient tokenizer (the fence's shlex) reads several shapes otherwise than the
shell does: a `#` comment holding an apostrophe, a quoted `"S=…"`, `$'…'`, `$S:h`, `=cmd`,
zsh's `<->` glob (review of 2026-12-08, all reproduced). Paths are still judged by the fence
engine (`fence_what`), symlinks included. What passes:

- words of plain characters and double-quoted spans; no `'`, backslash (but `\\n`, `\\t` in
  quotes), backtick, `#`, `!`, `~`, `:`, glob or brace characters, and no word starting with `=`;
- separators `;`, newline, `&&` and `|`; redirections `<`, `>`, `>>` as words of their own;
- leading assignments of an absolute path to S, V, SP or d (the shapes the dialogs showed),
  standalone and never piped, and `$NAME` or `${NAME}` of those only, followed by `/`, a quote
  or the word's end;
- file utilities only, each with its own short option letters (those BSD and GNU read alike),
  before the operands, and no long option; no `=` in any argument (zsh's `printf %d` and
  `test -t` assign `NAME=n`), printf formats of `%s` and `%%` only, test and `[` one unary test.

An allow also skips auto mode's classifier, so no interpreter or shell runs a script through
it; rm, rmdir and mv act on scratch-folder paths only, by name and by target; recursive copies,
directory transfers, moving links and directory diffs get no answer. Other recursion needs
every operand in the scratch folder, and no option follows links; and nothing under .git,
.claude or a listed tool config, in the worktree or the scratch folder, is an operand or an
implicit copy/move target, compared without case (APFS). The list is no
wall: a worktree file a later command runs stays writable, as the brief asks. A write uses the
scratch folder in its own words or its pipeline: commands confined to the worktree get nothing
new. Plan mode and a call asking to leave the sandbox get no answer.
Removals finish the command, outside a pipeline, so a removed link or ancestor cannot change
later path resolution. Copy destinations must also lie inside a root by their own name.
Containment requires exact resolved paths; case aliases defer. Protected components are
checked in the original absolute pathname too, before resolving symlink parents. A regular
file with a second hard link defers (its bytes may be a file outside both roots), and a git
root that is HOME or holds it is no worktree.
The output forms of sort and uniq meet the same per-write scratch-folder requirement.

The scratch folder is computed, never read: Claude Code's hook payload names none (probed on
2.1.339, 2026-12-08). Two layouts: <tmp>/claude-<uid>/s/<n>/<PAD>, n being the first 16 hex
digits of sha256(session id) mod 10**12, zero-padded to 12 (2.1.339; matched 73 of 143
folders on one Mac), and the older <tmp>/claude-<uid>/<project slug>/<session id>/<PAD>.
A CLI that moves it again makes this hook silent, never wider.

A separate, read-only proof accepts the measured sed/grep/cut/head/tail/wc/cat/echo chains
over this session id's tool-results in the active CLAUDE_CONFIG_DIR (default .claude).
Only same-repository project slugs qualify; a supplied transcript_path must agree. The
scope registry must read and no confidential scope may own the session's repository.
No redirection, copying, traversal, symlink or multiply linked file qualifies, nor does a
repository nested in a confidential one or a repo, scope or login reached by the NAS root. Single
quotes and backslashes are understood only in sed's one literal address-print program;
other commands and the scratch proof retain their original lexer restrictions.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from typing import Any, Callable, List, Optional, Set, Tuple


PAD = "scratchpad"
NAMES = {"S", "V", "SP", "d"}
# Per verb: option letters that take no value, then letters that take the next word as their
# value (judged as a path all the same). Only letters that mean the same to BSD (macOS) and GNU
# tools: BSD cp -S, ls -I and ls -w take none where GNU's take one (review round 2). Anything
# else, rmdir -p, cp -R/-r/-L/-t, diff -r, any long option, gets no answer.
OPTIONS = {"cat": ("n", ""), "head": ("", "nc"), "tail": ("", "nc"), "wc": ("lwcm", ""),
           "ls": ("laA1htrSFdR", ""), "stat": ("", ""), "cp": ("fivnp", ""), "mv": ("fivn", ""),
           "rm": ("fivrR", ""), "mkdir": ("pv", ""), "rmdir": ("v", ""), "touch": ("c", ""),
           "diff": ("uqN", ""), "cmp": ("sl", ""), "sort": ("unrfbd", "koTS"), "uniq": ("cdui", "fs"),
           "cut": ("s", "dfbc"), "tr": ("dsc", ""), "tee": ("a", ""), "echo": ("ne", ""),
           "printf": ("", ""), "test": ("", ""), "[": ("", "")}
# Verbs that remove or move away what they name: scratch-folder operands only, by name and target.
SCRATCH_ONLY = {"rm", "rmdir", "mv"}
# Recursion: every operand in the scratch folder (links inside are removed or listed, not followed).
RECURSIVE_OPTIONS = {"ls": "R", "rm": "Rr"}
# Verbs that write what they name.
WRITERS = {"cp", "mv", "rm", "rmdir", "mkdir", "touch", "tee"}
# test and [: one unary file or string test; zsh reads -t's operand as arithmetic (an assignment).
TESTS = set("efdsrwxLhnz")
# Never an operand or implicit copy/move target, in the worktree or the scratch folder: git's hooks and config,
# Claude's settings and its worktrees, and the config some other tools read at start (a list, so
# never complete: any worktree file a later command runs, a check script among them, stays
# writable, as the brief asks). Compared lower-cased.
CLOSED = {".git", ".claude", ".mcp.json", ".envrc", ".vscode", ".idea", ".husky", ".gemini", ".codex",
          ".agents", ".githooks", ".cursor", ".zed", ".pre-commit-config.yaml", "lefthook.yml",
          ".lefthook.yml", "mise.toml", ".mise.toml"}
FILES = set(OPTIONS)
PATH_VALUE = re.compile(r"/[A-Za-z0-9_./-]*")
WORD_CHAR = re.compile(r"[A-Za-z0-9_./@%+,=${}-]")
QUOTED_CHAR = re.compile(r"[A-Za-z0-9_./@%+,=$ <>|;&{}-]")
fence = None   # secrets_guard, loaded once a command passes the grammar


def sed_program(raw: str) -> Optional[str]:
    """One quoted address or address range followed by p, with no shell expansion."""
    if len(raw) < 3 or raw[0] not in ("'", '"') or raw[-1] != raw[0]:
        return None
    program = raw[1:-1]
    if any(c in program for c in "\n\r;{}" + raw[0]):
        return None
    if raw[0] == '"' and any(c in program for c in '$`\\!'):
        return None
    address = r"(?:[0-9]+|\$|/(?:[^/\\\x00-\x1f\x7f]|\\[\\/.^$*+?()\[\]|ntr1-9-])+/)"
    return program if re.fullmatch(address + r"(?:," + address + r")?p", program) else None


def roots(data: dict) -> Optional[Tuple[str, str, Set[str]]]:
    """Current cwd first, as checkpoint does after EnterWorktree; never infer from tool input."""
    cwd, sid = data.get("cwd"), data.get("session_id")
    if not isinstance(cwd, str) or not os.path.isabs(cwd) or not isinstance(sid, str):
        return None
    if not re.fullmatch(r"[A-Za-z0-9_-]+", sid):
        return None
    # As in the core's _git_clean_env: -C alone does not override a hook's GIT_DIR.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    # Bytes, not text: text mode turns a root's own trailing "\r\n" into "\n" before the strip.
    result = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                            capture_output=True, timeout=2, env=env)
    tree = os.fsdecode(result.stdout.removesuffix(b"\n"))
    if result.returncode or not os.path.isabs(tree):
        return None
    # A repo at HOME (dotfiles) or above it is no session worktree: it would open .ssh and the rest.
    home = os.path.realpath(os.path.expanduser("~"))
    if os.path.commonpath([os.path.realpath(tree), home]) == os.path.realpath(tree):
        return None
    tmp = os.path.realpath(os.environ.get("CLAUDE_CODE_TMPDIR") or "/tmp")
    base = os.path.join(tmp, "claude-%d" % os.getuid())
    digest = int(hashlib.sha256(sid.encode()).hexdigest()[:16], 16) % 10 ** 12
    candidates = [os.path.join(base, "s", "%012d" % digest, PAD)]
    for start in {cwd, tree, os.environ.get("CLAUDE_PROJECT_DIR") or cwd}:
        slug = re.sub(r"[^A-Za-z0-9]", "-", start)
        if len(slug) <= 200:   # the CLI hashes longer ones; an unknown spelling is no allowance
            candidates.append(os.path.join(base, slug, sid, PAD))
    # /tmp's alias is fine; a redirected scratch folder is not
    pads = {pad for pad in candidates if os.path.realpath(pad) == pad}
    return (cwd, os.path.realpath(tree), pads) if pads else None


def lex(command: str, tool_results: bool = False) -> Optional[List[Tuple[str, List[str]]]]:
    """Raw words per segment, with the separator before it; None outside the grammar."""
    segs: List[Tuple[str, List[str]]] = []
    words: List[str] = []
    cur: Optional[str] = None
    quoted, sep, i, n = False, "", 0, len(command)

    def end(next_sep: str) -> bool:
        nonlocal words, sep
        if words:
            segs.append((sep, words))
            words, sep = [], next_sep
            return True
        # an empty segment: only a blank line or a stray `;` between whole commands
        if next_sep != ";" or sep not in ("", ";"):
            return False
        return True

    while i < n:
        c = command[i]
        nxt = command[i + 1] if i + 1 < n else ""
        if (tool_results and not quoted and cur is None and c in ("'", '"')
                and words in (["sed", "-n"], ["LC_ALL=C", "sed", "-n"])):
            close = command.find(c, i + 1)
            raw = command[i:close + 1]
            if close < 0 or sed_program(raw) is None:
                return None
            if command[close + 1:close + 2] not in ("", " ", "\t", "\n", ";", "&", "|"):
                return None
            words.append(raw)
            i = close + 1
            continue
        if quoted:
            if c == '"':
                quoted, cur = False, cur + c
            elif c == "\\" and nxt in ("n", "t"):
                cur, i = cur + c + nxt, i + 1
            elif QUOTED_CHAR.fullmatch(c) or (tool_results and c in "^[]()*?:"):
                cur += c
            else:
                return None
        elif c == '"':
            quoted, cur = True, (cur or "") + c
        elif c in " \t\n;&|<>[]":
            if cur is not None:
                words.append(cur)
                cur = None
            if c in " \t":
                pass
            elif c in "\n;":
                if not end(";"):
                    return None
            elif c == "&":
                if nxt != "&" or not end("&&"):
                    return None
                i += 1
            elif c == "|":
                if nxt == "|" or not end("|"):
                    return None
            else:
                token = ">>" if c == ">" and nxt == ">" else c
                after = command[i + len(token)] if i + len(token) < n else ""
                if command[i - 1:i] not in ("", " ", "\t", "\n") or after not in ("", " ", "\t", "\n"):
                    return None   # `2>`, `>&`, `<->`, `[x]`: never a plain redirection or test
                words.append(token)
                i += len(token) - 1
        elif WORD_CHAR.fullmatch(c):
            if cur is None and c == "=":
                return None   # zsh's EQUALS: `=cmd` is that command's path
            cur = (cur or "") + c
        else:
            return None
        i += 1
    if quoted:
        return None
    if cur is not None:
        words.append(cur)
    if words:
        segs.append((sep, words))
    elif sep not in ("", ";"):
        return None
    return segs


def expand(raw: str, variables: dict) -> Optional[str]:
    """Quotes removed and S, V, SP, d substituted; None for anything else a shell would expand."""
    if raw.startswith(('="', '"=')):
        return None
    out, i = [], 0
    while i < len(raw):
        c = raw[i]
        if c == '"':
            i += 1
            continue
        if c == "$":
            m = re.match(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)", raw[i:])
            if not m:
                return None
            name = m.group(1) or m.group(2)
            j = i + m.end()
            # $S:h, $S[1], $S(…): zsh modifiers and subscripts; ${S} is closed by its brace
            if name not in variables or (m.group(2) and raw[j:j + 1] not in ("", "/", '"')):
                return None
            out.append(variables[name])
            i = j
            continue
        if c in "{}":
            return None
        out.append(c)
        i += 1
    return "".join(out)


def load_fence():
    global fence
    if fence is None:
        import secrets_guard
        fence = secrets_guard
    return fence


def redirections(raw_words: list, variables: dict) -> Optional[Tuple[list, list, list]]:
    """Expanded (raw, value) words, output targets and input sources of one segment."""
    words, targets, sources = [], [], []
    k = 0
    while k < len(raw_words):
        raw = raw_words[k]
        if raw in ("<", ">", ">>"):
            value = expand(raw_words[k + 1], variables) if k + 1 < len(raw_words) else None
            if value is None:
                return None
            (sources if raw == "<" else targets).append(value)
            k += 2
            continue
        value = expand(raw, variables)
        if value is None or value.startswith("="):
            return None
        words.append((raw, value))
        k += 1
    return words, targets, sources


def split_args(verb: str, rest: list) -> Optional[Tuple[str, list, list]]:
    """Option letters, operands and option values; None outside the verb's own grammar."""
    if verb not in FILES:
        return None
    if verb == "[":
        if not rest or rest[-1] != "]":
            return None
        rest = rest[:-1]
    if verb in ("test", "[") and not (len(rest) == 2 and len(rest[0]) == 2 and rest[0][0] == "-"
                                      and rest[0][1] in TESTS):
        return None
    flags_ok, takes = OPTIONS[verb]
    letters, operands, values = "", [], []
    pending_value = False
    for word in (rest[1:] if verb in ("test", "[") else rest):
        if pending_value:
            values.append(word)
            pending_value = False
            continue
        if word.startswith("-") and not operands:
            numeric = verb in ("head", "tail") and re.fullmatch(r"-[0-9]+", word)
            if not numeric and not re.fullmatch(r"-[A-Za-z]+", word):
                return None   # no long option, `--`, `-` or joined value
            flags = "" if numeric else word[1:]
            if any(f not in flags_ok + takes for f in flags) or any(f in takes for f in flags[:-1]):
                return None
            pending_value = bool(flags) and flags[-1] in takes
            letters += flags
            continue
        if word.startswith("-"):
            return None   # an option after an operand is a file named -x to BSD tools
        operands.append(word)
    if pending_value:
        return None
    if verb == "printf" and (not operands or not re.fullmatch(r"(?:[^%]|%[s%])*", operands[0])):
        return None   # %s and %% only: zsh evaluates %d's argument, %n writes
    return letters, operands, values


def transfer_paths(verb: str, operands: List[str], cwd: str,
                   judge: Callable[..., Optional[bool]]) -> bool:
    """Check copy/move source types and direct/implicit destination paths."""
    if verb not in ("cp", "mv") or len(operands) < 2:
        return True
    if verb == "cp" and judge(operands[-1], cwd, require_name=True) is None:
        return False
    dest = fence.resolve(operands[-1], cwd, follow=False)
    for src in operands[:-1]:
        # A final slash or /. must not hide the link itself in resolve's dirname.
        source = fence.resolve(os.path.normpath(src), cwd, follow=False)
        if os.path.isdir(source) or (verb == "mv" and os.path.islink(source)):
            # A directory can carry nested links to a name later segments use; moving
            # even one relative link changes its target. The proof reads today's tree,
            # so it must not approve commands that install links at new paths.
            return False
        # The child a folder destination makes, even if an earlier segment creates it.
        if judge(os.path.join(dest, os.path.basename(os.path.normpath(src))), cwd,
                 require_name=verb == "cp") is None:
            return False
    return True


def exact_inside(path: str, dirs: List[str]) -> bool:
    """A deny wall's case folding is insufficient evidence for an allowance."""
    return any(path == root or path.startswith(root.rstrip(os.sep) + os.sep) for root in dirs)


def judge_path(path: str, here: str, allowed: Any, scratch: Any,
               require_name: bool = False) -> Optional[bool]:
    """True in the scratch folder, False elsewhere in the tree, None when not allowed."""
    if (not path or any(c in path for c in "$~*?[]{}:=") or ".." in path.split("/")
            or fence.passed(fence.joined(path, here))   # to or through the NAS root: a link there is not followed
            or not fence.fence_what("Read", {"file_path": path}, here, allowed)):
        return None
    resolved = fence.resolve(path, here)
    own = fence.resolve(os.path.normpath(path), here, follow=False)
    if not exact_inside(resolved, allowed.dirs):
        return None   # Darwin may have distinct directories whose names differ only in case
    try:
        st = os.stat(resolved)
    except (FileNotFoundError, NotADirectoryError):
        st = None   # nothing there yet, or a file destination's implicit child, which never is
    if st is not None and stat.S_ISREG(st.st_mode) and st.st_nlink > 1:
        return None   # a hard link shares its bytes with a name outside both roots (a uv venv's cache)
    if require_name and not exact_inside(own, allowed.dirs):
        return None   # cp -f can replace the link itself when opening its target fails
    # Parent resolution can erase a protected component; keep the original spelling too.
    original = os.path.abspath(os.path.join(here, path))
    for spelling in {original, own, resolved}:
        for root in allowed.dirs:
            rel = os.path.relpath(spelling.lower(), root.lower()).split(os.sep)
            if rel[0] != ".." and CLOSED & set(rel):
                return None
    return exact_inside(resolved, scratch.dirs) and bool(
        fence.fence_what("Read", {"file_path": path}, here, scratch))


def proof(command: str, cwd: str, tree: str, pads: Set[str]) -> bool:
    if not command or len(command) > 65536:
        return False
    segs = lex(command)
    if not segs:
        return False
    load_fence()
    allowed = fence.Rules([tree] + sorted(pads), None, fence.FENCE_CANDIDATE, fence.FENCE_HARMLESS, fence=True)
    scratch = fence.Rules(sorted(pads), None, fence.FENCE_CANDIDATE, fence.FENCE_HARMLESS, fence=True)
    variables: dict = {}
    seen_scratch, started, changed_dir = False, False, False
    pipeline_uses, pipeline_writes = False, False

    def judge(path: str, here: str, require_name: bool = False) -> Optional[bool]:
        return judge_path(path, here, allowed, scratch, require_name)

    def named_in_pad(path: str, here: str) -> bool:
        """The name itself, not a link's target, lies in the scratch folder."""
        own = fence.resolve(path, here, follow=False)
        return any(own.startswith(pad + os.sep) for pad in pads)

    for index, (sep, raw_words) in enumerate(segs):
        # After cd, && gates each whole pipeline; | joins stages inside that group.
        if changed_dir and sep not in ("&&", "|"):
            return False
        next_sep = segs[index + 1][0] if index + 1 < len(segs) else ""
        first = re.fullmatch(r"([A-Za-z]+)=(\"?)([^\"]*)\2", raw_words[0])
        if first and first.group(1) in NAMES:
            name, value = first.group(1), first.group(3)
            if (started or len(raw_words) != 1 or next_sep == "|" or sep == "|"
                    or not PATH_VALUE.fullmatch(value) or judge(value, cwd) is None):
                return False
            variables[name] = value
            continue
        started = True
        split = redirections(raw_words, variables)
        if split is None:
            return False
        words, targets, sources = split
        source_verdicts = [judge(p, cwd) for p in sources]
        if None in source_verdicts:
            return False
        reads = any(source_verdicts)
        if not words or words[0][0] != words[0][1]:
            return False   # the verb is a plain word, never quoted or expanded
        verb, rest = words[0][1], [v for _, v in words[1:]]
        if any("=" in word for word in rest):
            return False   # zsh's printf %d and test -t assign NAME=n; no path needs one
        if verb == "cd":
            if (changed_dir or sep not in ("", ";") or next_sep != "&&" or targets or len(rest) != 1
                    or not rest[0].startswith(("/", "./")) or judge(rest[0], cwd) is None
                    or not os.path.isdir(fence.resolve(rest[0], cwd))):
                return False
            cwd, changed_dir = fence.resolve(rest[0], cwd), True
            continue
        parts = split_args(verb, rest)
        if parts is None:
            return False
        letters, operands, values = parts
        if verb == "ls" and not operands:
            operands = ["."]   # ls reads cwd even when the command names no directory
        verdicts = [judge(p, cwd) for p in operands + values + targets]
        if any(v is None for v in verdicts):
            return False
        in_pad = verdicts[:len(operands)]
        if verb in SCRATCH_ONLY and not (all(verdicts) and all(named_in_pad(p, cwd) for p in operands)):
            return False
        if verb in ("rm", "rmdir") and (next_sep or sep == "|"):
            return False   # no filesystem simulation: removal cannot precede or race later path use
        if any(f in RECURSIVE_OPTIONS.get(verb, "") for f in letters) and not all(in_pad):
            return False
        if verb == "diff" and any(os.path.isdir(fence.resolve(p, cwd)) for p in operands):
            return False   # even without -r, diff reads implicit children and follows their links
        if not transfer_paths(verb, operands, cwd, judge):
            return False
        uses = any(verdicts) or reads
        writes = (verb in WRITERS or targets or (verb == "sort" and "o" in letters)
                  or (verb == "uniq" and len(operands) > 1))
        seen_scratch |= uses
        pipeline_uses |= uses
        pipeline_writes |= bool(writes)
        if next_sep != "|":
            if pipeline_writes and not pipeline_uses:
                return False   # every write needs scratch participation in this complete pipeline
            pipeline_uses, pipeline_writes = False, False
    return started and seen_scratch


def result_expand(raw: str, variables: dict) -> Optional[str]:
    """Keep a space-bearing variable quoted, independent of the shell's word-split setting."""
    quoted = False
    for index, char in enumerate(raw):
        if char == '"':
            quoted = not quoted
        elif char == "$" and not quoted:
            value = expand(raw[index:], variables)
            if value is None or any(c.isspace() for c in value):
                return None
    return expand(raw, variables)


def result_args(verb: str, raw: list, variables: dict) -> Optional[list]:
    """File operands of a read-only stage; option values and patterns are never paths."""
    if verb == "sed":
        if len(raw) < 2 or raw[0] != "-n" or sed_program(raw[1]) is None:
            return None
        raw = raw[2:]
    else:
        if verb not in {"grep", "cut", "head", "tail", "wc", "cat", "echo"}:
            return None
    args = [result_expand(word, variables) for word in raw]
    if any(word is None or "=" in word for word in args):
        return None
    if verb == "echo":
        return [] if not args else None   # the measured chain's blank separator
    if verb == "grep":
        if args[:1] == ["-n"]:
            args = args[1:]
        if not args or args[0].startswith("-"):
            return None
        args = args[1:]
    elif verb == "cut":
        if len(args) >= 2 and args[0] == "-c":
            selection, args = args[1], args[2:]
        elif args and args[0].startswith("-c"):
            selection, args = args[0][2:], args[1:]
        else:
            return None
        if not re.fullmatch(r"[0-9]+(?:-[0-9]+)?", selection):
            return None
    elif verb in ("head", "tail"):
        if args and re.fullmatch(r"-[0-9]+", args[0]):
            args = args[1:]
        elif len(args) >= 2 and args[0] in ("-n", "-c") and re.fullmatch(r"[0-9]+", args[1]):
            args = args[2:]
    elif verb in ("wc", "cat"):
        if args and re.fullmatch(r"-[%s]+" % ("lwcm" if verb == "wc" else "n"), args[0]):
            args = args[1:]
    return args if all(word and not word.startswith("-") for word in args) else None


def result_login() -> str:
    """The active login's config dir as spelled, with nothing looked up."""
    return os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join("~", ".claude"))


def confidential_session(common: Any, registry: dict, identities: Set[str]) -> bool:
    """Whether a confidential scope owns an identity or a folder above it (a submodule, a nested clone), or this cannot
    be told without a lookup under the NAS root: the core resolves each path and each absolute entry it compares."""
    sealed = {name: scope for name, scope in (registry.get("scopes") or {}).items()
              if isinstance(scope, dict) and scope.get("confidential") is True}
    if not sealed:
        return False
    entries = [e for scope in sealed.values() for e in scope.get("repos") or []]
    compared = identities | {str(common.PROJECTS)} | {e for e in entries if isinstance(e, str) and os.path.isabs(e)}
    if any(fence.passed(path) for path in compared):
        return True
    spelled = identities | {fence.real(path) for path in identities}
    folders = spelled | {str(parent) for path in spelled for parent in Path(path).parents}
    # One scope at a time: an open umbrella listed first hides none.
    return any(common.scope_of_repo(folder, reg={**registry, "scopes": {name: scope}})[0]
               for name, scope in sealed.items() for folder in folders)


def result_roots(data: dict, cwd: str, tree: str) -> Set[str]:
    """Own session roots only, after one readable registry snapshot and every scope's verdict. Real paths come from
    the guard's walk (fence.real), which looks nothing up under the NAS root; a login reached through it is refused."""
    login = result_login()
    if not os.path.isabs(login) or fence.passed(login) or fence.real(login) != login:
        return set()   # before the core loads: its finder looks for plugins under the login
    from design_route import core
    common = core()
    registry, unreadable = common.read_registry()
    if unreadable or not isinstance(registry, dict):
        return set()
    records = common.worktree_records(tree)
    if not records:
        return set()
    trees = {tree, *records}
    starts = trees | {cwd}
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    if project and os.path.isabs(project) and exact_inside(fence.real(project), sorted(trees)):
        starts.add(project)
    identities = starts | ({project} if project and os.path.isabs(project) else set())
    if confidential_session(common, registry, identities):
        return set()
    slugs = {re.sub(r"[^A-Za-z0-9]", "-", start) for start in starts}
    slugs = {slug for slug in slugs if len(slug) <= 200}
    transcript = data.get("transcript_path")
    if transcript is not None:
        # Ordinary Claude Code transcript: no content is opened to establish this identity.
        expected = {os.path.join(login, "projects", slug, data["session_id"] + ".jsonl")
                    for slug in slugs}
        if transcript not in expected:
            return set()
        slugs = {Path(transcript).parent.name}
    return {os.path.join(login, "projects", slug, data["session_id"], "tool-results") for slug in slugs}


def result_path(path: str, dirs: Set[str], rules: Any, directory: bool = False) -> Optional[str]:
    """An exact, existing file (or assignment's root), without following any login-path link."""
    if (not os.path.isabs(path) or any(c in path for c in "$~*?[]{}:=")
            or any(part in ("", ".", "..") for part in path.split("/")[1:])):
        return None
    root = path if directory and path in dirs else os.path.dirname(path)
    if root not in dirs or (not directory and path.lower().endswith(".jsonl")):
        return None
    if fence.passed(path) or not fence.fence_what("Read", {"file_path": path}, root, rules):
        return None
    if fence.real(path) != path:
        return None
    kind = os.lstat(path)
    if directory and path == root:
        return root if stat.S_ISDIR(kind.st_mode) else None
    return root if stat.S_ISREG(kind.st_mode) and kind.st_nlink == 1 else None


def result_proof(command: str, data: dict, cwd: str, tree: str) -> bool:
    """Read-only chains cannot borrow scratch writes, worktree reads or another login."""
    segs = lex(command, tool_results=True)
    if not segs:
        return False
    variables, paths = {}, []
    started, changed_dir = False, False
    for index, (sep, words) in enumerate(segs):
        next_sep = segs[index + 1][0] if index + 1 < len(segs) else ""
        if any(word in ("<", ">", ">>", "[", "]") for word in words):
            return False   # before any verb reads its words: grep would take a bare `>` for its pattern
        assignment = re.fullmatch(r"([FDfTSPR])=(\"?)([^\"]+)\2", words[0])
        if assignment:
            if started or len(words) != 1 or sep == "|" or next_sep == "|":
                return False
            name, value = assignment.group(1), assignment.group(3)
            variables[name] = value
            paths.append((value, True))
            continue
        if words[0] == "cd":
            if (started or changed_dir or len(words) != 2 or next_sep not in (";", "&&")
                    or expand(words[1], {}) != tree):
                return False
            changed_dir = True
            continue
        started = True
        if words[:1] == ["LC_ALL=C"]:
            words = words[1:]
            if words[:1] != ["sed"]:
                return False
        if not words:
            return False
        operands = result_args(words[0], words[1:], variables)
        if operands is None or (not operands and sep != "|" and words[0] != "echo"):
            return False
        paths.extend((p, False) for p in operands)
    if not started or not paths or not any(not directory for _, directory in paths):
        return False
    if not all(path.startswith(result_login() + "/projects/") for path, _ in paths):
        return False   # most chains end here, before the registry and the repo's records are read
    try:
        load_fence()
        dirs = result_roots(data, cwd, tree)
        if not dirs:
            return False
        rules = fence.Rules(sorted(dirs), None, fence.FENCE_CANDIDATE, fence.FENCE_HARMLESS, fence=True)
        used = {result_path(p, dirs, rules, directory) for p, directory in paths}
        return None not in used and len(used) == 1
    except Exception:  # cq: broad-except a failed read supplies no affirmative permission
        return False


def approvable(data: dict) -> bool:
    if (data.get("hook_event_name") != "PreToolUse" or data.get("tool_name") != "Bash"
            or data.get("regatta_cli") not in (None, "", "claude-code")
            or data.get("permission_mode") not in (None, "default", "acceptEdits", "auto")):
        return False
    inp = data.get("tool_input")
    if (not isinstance(inp, dict) or not isinstance(inp.get("command"), str)
            or inp.get("run_in_background") or inp.get("dangerouslyDisableSandbox")):
        return False
    if len(inp["command"]) > 65536 or lex(inp["command"], tool_results=True) is None:
        return False   # most commands end here, before a git lookup or the fence's import
    context = roots(data)
    return bool(context and (proof(inp["command"], *context)
                             or result_proof(inp["command"], data, *context[:2])))


def main() -> None:
    if approvable(json.load(sys.stdin)):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
              "permissionDecision": "allow",
              "permissionDecisionReason": "Session scratch file work or read-only saved tool output"}}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
        # Uncertainty never supplies permission, and never denies another road.
        pass
