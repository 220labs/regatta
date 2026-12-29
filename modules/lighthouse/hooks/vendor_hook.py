#!/usr/bin/env python3
"""vendor_hook — a Claude Code PreToolUse guard, run unchanged inside another CLI's own hooks. Stdlib, Python 3.9.

    python3 <lighthouse>/hooks/vendor_hook.py <cli> guards         every guard at once, then the trailer: the entry
    python3 <lighthouse>/hooks/vendor_hook.py <cli> <guard.py>     one guard's decision, in <cli>'s words
    python3 <lighthouse>/hooks/vendor_hook.py <cli> trailer        a `git commit` gains the CLI's Co-Authored-By

`<cli>` is `codex` (Codex's ~/.codex/hooks.json) or `antigravity` (its ~/.gemini/config/hooks.json);
bin/vendor-hooks writes one `guards` entry into each (vendor-hooks-names, 2026-10-31: three entries with one
command prefix read as one hook three times in Codex's /hooks, and cost three approvals and three Python starts
per tool call). `guards` runs GUARDS at once — secrets_guard and wharf's checkpoint, each with the whole budget —
and answers the first deny in that order; with no deny, the trailer. atlas's vault is secrets_guard's wall for a vendor's call (`vault_wall`). The one-guard and `trailer` forms are what a home not yet re-applied still runs,
and what a suite judges one rule by. Why (the owner's D2-A, 2026-10-29,
docs/codex-agy-gaps-2026-10-29.md): one rule set, each CLI's own socket — so the decision code stays the
guard's alone, never a copy, and this file only translates. One adapter per payload shape:

- In: the CLI's PreToolUse stdin becomes one Claude-shaped payload per thing the call touches
  (`hook_event_name`, `tool_name`, `tool_input`, `cwd`, `session_id`, and `regatta_cli`, which the
  checkpoint hook reads to judge a vendor's call by its gates alone, without the worktree lock; and
  `regatta_start`, the session's starts from the CLI's own record (session_starts), by which secrets_guard's
  fence judges the call: `cwd` is the call's workdir, which the model names); and `regatta_workspace`, the
  session's own workspace (Antigravity's workspacePaths, Codex's start), which exempts a vault from the vault wall.
  - Codex (its hook schema, codex-cli 0.162's embedded `pre-tool-use.command.input`; the hooks docs):
    `tool_name` `Bash` (or its unified-exec names) with `tool_input.command` (or `cmd`) and an optional
    `workdir` (codex-cli 0.166+ sends `Bash` with `command` alone and the workdir as the event's `cwd`). A command is a string, or an argv list: `["bash", "-lc", "<script>"]` (any of SHELLS, any
    flag cluster ending in `c`) is judged as the script itself, since the guards read shell text and a
    joined argv hides it in quotes; any other list is joined as the shell would read it. `write_stdin`'s
    `chars` (text typed into a running shell) is judged as a command too. `apply_patch` with the patch in `tool_input.command`, one Write per `*** Add File:` or
    `*** Move to:`, one Edit per `*** Update File:` or `*** Delete File:`; a Claude tool name passes as it
    is. MCP tools and the rest touch nothing a guard reads: no payload, so they pass.
  - Antigravity (its hooks docs; tool names read from this Mac's sessionpipe outbox and the agy binary,
    2026-10-29, which disagree with the docs, so both are taken): `toolCall.name` and `toolCall.args`,
    PascalCase. `run_command` (`CommandLine`, `Cwd`) → Bash, and `send_command_input`/`write_stdin` (text
    typed into a running command) → Bash of each text argument; the readers (`view_file`, `read_file`,
    `view_code_item`, `view_file_outline`, `view_content_chunk`, `read_url_content` for a `file:` URL,
    `read_terminal`) → one Read per path-like argument; `write_to_file`/`write_file`/`create_file` → Write;
    `replace_file_content`/`multi_replace_file_content`/`edit_file`/`delete_file` → Edit; `list_dir`/
    `find_by_name` → Glob; `grep_search`/`codebase_search`/`code_search` → Grep. A path-like argument is
    one whose value is absolute, `~`-led or a `file:` URI, or whose key names a path (AG_PATH_KEYS), a list's
    items included: the agy binary's schemas are not all readable, so no tool is trusted to one key name.
    `read_terminal` carries no path today (it reads a terminal a guarded command wrote to); it is listed so
    one would be judged. The cwd is `Cwd`, else the first of `workspacePaths`, else this process's.
- Out: a guard's `permissionDecision: deny` (or its exit 2, stderr the reason) is the CLI's deny. Codex
  takes Claude's own shape (its `pre-tool-use.command.output`), so the reason passes as it is; an allow
  prints nothing. Antigravity reads stdout as its answer: nothing to carry on (its own permission flow
  then decides), `{"decision": "deny", "reason": …}` to refuse. Never `{}`: agy 1.5.2 denies the call on
  it, as on an `overwrite` with no `decision` (live probes on a Linux node, 2026-11-06:
  docs/agy-linux-probe-2026-11-06.md item 7; every tool of an Argon build whose only hook was this one would
  be denied at its first turn). Probed on agy 1.5.2 alone.
- `trailer` (F12): Claude Code adds its own Co-Authored-By; nothing did for the others. A Bash call whose
  whole command is one simple `git commit` (simple_commit: no operator, substitution, heredoc or newline,
  so nothing else rides along) with no Co-Authored-By in it gains `--trailer 'Co-Authored-By: <CLI> <model>
  <noreply@vendor>'`, the model read from the payload (`model`, `modelName`), through the CLI's input
  rewrite. Antigravity's is `overwrite` with `"decision": "allow"`, which agy 1.5.2 needs to run it (the
  same probes: without the decision it denies the call). Codex 0.162.1 refuses `updatedInput` without `permissionDecision: allow` (its
  binary's "PreToolUse hook returned updatedInput without permissionDecision:allow"), so its rewrite is an
  allow: given only to that one simple commit, and only once both guards pass the rewritten command
  (decide), so the allow never carries a command a guard would refuse.

- `BypassSandbox` (D2 A, docs/vendor-github-parity-redo-2026-12-21.md S6): Antigravity's sandbox has no network, so an
  unattended turn's `run_command` may ask to leave it for one thing, a gh call: one plain command (run_gh's `plain()`)
  whose first word is wharf's gh gate by its own path (GATE), which the gate's policy passes in remote-only mode
  (bypass_why). A bare `gh` is refused with that path as the hint, since a PATH would decide what runs. The guards then
  judge the same call as the bare `gh` the gate stands for. This one call fails closed: a guard with no answer, no guard
  there, or a crash of this file refuses it.

Fails open, as the guards do, but for that call: a crash, a guard that times out or prints no JSON lets the call through
(Codex itself continues past a failed hook: its docs). Every guard run of one call — all of GUARDS and the
trailer's second pass, in the `guards` form — shares BUDGET seconds, under the entry's 30 s timeout (an apply_patch of many files would otherwise outlive it and be killed
mid-judgement); past it the rest is not judged, said on stderr. A call this cannot translate is not judged —
tests/parity.sh is what shows such a gap, as a red row. Tests: tests/parity.sh.
"""
import concurrent.futures
import functools
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.parse

BUDGET = 25   # seconds for every guard run of one call together; each entry's own timeout is 30 (bin/vendor-hooks)
try:   # a suite shortens it (tests/parity.sh); never longer
    BUDGET = min(BUDGET, float(os.environ.get("VENDOR_HOOK_BUDGET") or BUDGET))
except ValueError:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
# the guards `guards` runs, at once (its answer the first deny in this order), and a trailer's allow must pass first (bin/vendor-hooks' guards() names the
# same two from the same checkout: this file sits at <root>/modules/lighthouse/hooks)
GUARDS = (os.path.join(HERE, "secrets_guard.py"),
          os.path.join(os.path.dirname(os.path.dirname(HERE)), "wharf", "hooks", "checkpoint.py"))
GATE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "wharf", "gate", "gh")   # never gh-owner beside it
CLIS = ("codex", "antigravity")
# the entry forms this adapter answers; bin/vendor-hooks reads this line and refuses to write a `guards` entry
# for an adapter without it: an older one read `guards` as a guard path that is not there, and allowed every call
# (the finish review, 2026-10-31)
ENTRIES = ("guards", "trailer")   # one line, as it is: bin/vendor-hooks' adapter_ok() matches it as text
# (the trailer's name, its address): who a commit made in that CLI is co-authored by
VENDORS = {"codex": ("Codex", "noreply@openai.com"), "antigravity": ("Antigravity", "noreply@google.com")}

CODEX_SHELL = {"Bash", "exec_command", "shell", "local_shell", "unified_exec"}
CODEX_STDIN = {"write_stdin"}   # unified exec: text typed into a running shell (`chars`)
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
CLAUDE_TOOLS = {"Bash", "Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Grep", "Glob"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
AG_TOOLS = {   # Antigravity's tool → Claude's
    "run_command": "Bash", "manage_task": "Task",
    "send_command_input": "Stdin", "write_stdin": "Stdin",
    "view_file": "Read", "read_file": "Read", "view_code_item": "Read", "view_file_outline": "Read",
    "view_content_chunk": "Read", "read_url_content": "Read", "read_terminal": "Read",
    "write_to_file": "Write", "write_file": "Write", "create_file": "Write",
    "replace_file_content": "Edit", "multi_replace_file_content": "Edit", "edit_file": "Edit", "delete_file": "Edit",
    "list_dir": "Glob", "find_by_name": "Glob",
    "grep_search": "Grep", "codebase_search": "Grep", "code_search": "Grep",
}
# keys whose value is a path even when relative; any other key counts only for an absolute, ~ or file: value
AG_PATH_KEYS = {"AbsolutePath", "TargetFile", "Path", "FilePath", "File", "DirectoryPath", "SearchDirectory",
                "SearchPath", "Directory", "TargetDirectories", "Url", "Uri", "Paths", "Files",
                # the snake_case tools' own (`write_file`, `edit_file`, `read_file`; the finish review, 2026-10-31)
                "file_path", "path", "absolute_path", "target_file", "directory", "dir_path", "paths"}
# keys that hold text, never a path, however it starts (a file's new content may begin with `/`)
AG_TEXT_KEYS = {"CodeContent", "ReplacementContent", "TargetContent", "Content", "Target", "Replacement",
                "Instruction", "Query", "Pattern", "Description", "explanation", "ReplacementChunks",
                "CodeMarkdownLanguage", "Includes", "Excludes", "content", "new_string", "old_string",
                "new_content", "old_content", "text", "query", "pattern", "instruction", "description", "CodeEdit"}
AG_STDIN_SKIP = {"CommandId", "ProcessID", "ProcessId", "Name", "WaitMs", "WaitMsBeforeAsync", "SafeToAutoRun",
                 "explanation", "Terminate", "SessionId", "session_id", "yield_time_ms", "max_output_tokens"}
PATCH_FILE = re.compile(r"^\*\*\* (Add File|Update File|Delete File|Move to): (.+?)\s*$", re.M)
# `git commit` at the start of a command, global options allowed: where the trailer goes (simple_commit)
COMMIT_RE = re.compile(r"^(\s*git(?:\s+(?:-C\s+\S+|-c\s+\S+|--git-dir(?:=|\s+)\S+"
                       r"|--work-tree(?:=|\s+)\S+|--no-pager))*\s+commit)(?=\s|$)")


def shell_script(v):
    """The index of the script in an argv list `[<sh>, <flags…c>, <script>, …]` (SHELLS, any path; the last
    flag cluster ending in `c`, as `-c`, `-lc`, `-ec`), or None."""
    if not (isinstance(v, list) and len(v) >= 3 and all(isinstance(x, str) for x in v)):
        return None
    if os.path.basename(v[0]) not in SHELLS:
        return None
    i = 1
    while i < len(v) and re.match(r"^-[A-Za-z]+$", v[i]):
        if v[i].endswith("c"):
            return i + 1 if i + 1 < len(v) else None
        i += 1
    return None


def _text(v):
    """A command as the guards read it: a string as it is; an argv list that runs a shell script, the script
    (shlex.join would quote it whole, and no guard looks inside a quoted word); another list joined."""
    if isinstance(v, str):
        return v
    i = shell_script(v)
    if i is not None:
        return v[i]
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        return shlex.join(v)
    return ""


def _abs(p, cwd):
    if "\x00" not in p:
        try:
            p = os.path.expanduser(p)
        except ValueError:
            return p
    return p if os.path.isabs(p) else os.path.join(cwd, p)


def workspace_paths(value):
    """Antigravity's workspacePaths as absolute local paths: a file:// URI decoded, a plain absolute path
    kept, a remote URI or a relative one left out (keel's sheep_gate reads them the same way)."""
    out = []
    for p in value if isinstance(value, list) else []:
        if not isinstance(p, str) or not p:
            continue
        if p[:5].lower() == "file:":
            p = urllib.parse.unquote(urllib.parse.urlparse(p).path)
        elif re.match(r"^[a-z][a-z0-9+.-]*://", p, re.I):
            continue
        if os.path.isabs(p) and p not in out:
            out.append(p)
    return out


def patch_calls(text, cwd):
    """[(Claude tool, absolute path)] for each file an apply_patch body adds, moves to, updates or deletes."""
    out = []
    for kind, path in PATCH_FILE.findall(text or ""):
        out.append(("Write" if kind in ("Add File", "Move to") else "Edit", _abs(path, cwd)))
    return out


def codex_cwd(ev):
    """The call's cwd from Codex's event, absolute, or None: the session's cwd before codex-cli 0.166, the call's
    workdir since (so never the session's start: session_starts)."""
    cwd = ev.get("cwd")
    return os.path.abspath(os.path.expanduser(cwd)) if isinstance(cwd, str) and cwd else None


def codex_calls(ev):
    """Codex's PreToolUse payload → [(Claude tool, tool_input, cwd)]."""
    name, ti = ev.get("tool_name"), ev.get("tool_input")
    cwd = codex_cwd(ev) or os.getcwd()
    ti = ti if isinstance(ti, dict) else {"command": ti}
    if name in CODEX_SHELL or name in CODEX_STDIN:
        wd = ti.get("workdir") if isinstance(ti.get("workdir"), str) and ti.get("workdir") else None
        raw = ti.get("chars") if name in CODEX_STDIN else (ti.get("command") if "command" in ti else ti.get("cmd"))
        return [("Bash", {"command": _text(raw)}, _abs(wd, cwd) if wd else cwd)]
    if name == "apply_patch":
        body = _text(ti.get("command")) or _text(ti.get("input")) or _text(ti.get("patch"))
        return [(tool, {"file_path": p}, cwd) for tool, p in patch_calls(body, cwd)]
    if name in CLAUDE_TOOLS:
        return [(name, ti, cwd)]
    return []


def ag_paths(args, cwd):
    """Every path-like argument of an Antigravity call (the docstring), absolute, in order, each once."""
    out = []
    for k, v in args.items():
        if k in AG_TEXT_KEYS:
            continue
        for x in v if isinstance(v, list) else [v]:
            if not isinstance(x, str) or not x:
                continue
            if x[:5].lower() == "file:":
                x = urllib.parse.unquote(urllib.parse.urlparse(x).path)
            elif re.match(r"^[a-z][a-z0-9+.-]*://", x, re.I):
                continue   # a web URL reads no file here
            elif not (x.startswith(("/", "~")) or k in AG_PATH_KEYS):
                continue
            p = _abs(x, cwd)
            if p not in out:
                out.append(p)
    return out


def ag_call(ev):
    call = ev.get("toolCall") if isinstance(ev.get("toolCall"), dict) else {}
    name = call.get("name") if isinstance(call.get("name"), str) else (ev.get("toolName") or ev.get("tool_name"))
    args = call.get("args") if isinstance(call.get("args"), dict) else (ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {})
    return (name if isinstance(name, str) else None), args


def ag_cwd(ev):
    wp = next(iter(workspace_paths(ev.get("workspacePaths"))), None)
    if wp:
        return wp
    if os.environ.get("REGATTA_UNATTENDED") and os.environ.get("REGATTA_WORKTREE"):
        return os.path.abspath(os.path.expanduser(os.environ["REGATTA_WORKTREE"]))
    return os.getcwd()


# agy's own tools that touch no path and run nothing (polling a started command, waiting): allowed unattended beside
# AG_TOOLS, as main allowed them and the council's agy_hook.py ALLOW records them; sed_file edits a file and stays out
AG_UNATTENDED_PASS = {"command_status", "wait", "wait_5_seconds"}


def ag_unattended_deny(ev):
    """Why an unattended Antigravity call is denied before the guards run, or None."""
    if not os.environ.get("REGATTA_UNATTENDED"):
        return None
    name, args = ag_call(ev)
    if name in AG_UNATTENDED_PASS:
        return None
    if not name or name not in AG_TOOLS or name == "read_url_content":
        return f"regatta vendor-hooks: tool {name or '<unnamed>'!r} is not allowed in an unattended Antigravity run"
    return bypass_why(ev) if ag_is_bypass("antigravity", ev) else None


def ag_is_bypass(cli, ev):
    """True for an unattended Antigravity command that asks to run outside its sandbox."""
    name, args = ag_call(ev)
    return bool(cli == "antigravity" and os.environ.get("REGATTA_UNATTENDED") and name == "run_command"
                and (args.get("BypassSandbox") or args.get("bypass_sandbox")))


def _peer(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)   # cq: path-load wharf's gate, by the path the grant is for
    return mod


def bypass_why(ev):
    """Why a call that leaves the sandbox is refused, or None: the docstring's one form, from a turn whose record says
    remote-only (an adapter's stamp: without it the gate would run gh in the turn's own folder) and whose gh is the
    gate's. The repository, the fence and the run's own pull request are the gate's to judge, which reads them itself."""
    no = "regatta vendor-hooks: run_command BypassSandbox refused: "
    try:
        hooks = os.path.join(os.path.dirname(os.path.dirname(GATE)), "hooks")
        sys.path[:0] = [hooks, os.path.join(os.path.dirname(HERE), "lib")]   # cq: path-load wharf's policy, and the lib that finds the core
        import find_core
        find_core.add()
        import gh_policy
        import run_context
        import run_gh
        gate, line = _peer("_vendor_hook_gate", os.path.join(os.path.dirname(GATE), "gh.py")), ag_call(ev)[1].get("CommandLine")
        words = run_gh.plain(line, GATE) if isinstance(line, str) else None
        if words is None:
            return no + ("it passes one plain gh command alone (no pipe, redirect, variable or second command), started by "
                         "the gate's own path: %s pr view 7" % GATE)
        record, cwd = run_context.read(), ag_calls(ev)[0][2]
        roots = record.get("roots") or {}
        real = gate.landed(GATE)
        if not record.get("remote_only") or os.environ.get("GH_TOKEN") != "gh-gate" \
                or any(real.startswith(gate.landed(r).rstrip("/") + "/") for r in roots):
            return no + "this turn has no gh gate of its own (its record, its environment, or a gate inside its own folder)"
        # agy runs the text in `$SHELL -c`, which first reads a file these name: the turn's own .zshenv where none does
        if gate.landed(os.environ.get("ZDOTDIR") or "/") != gate.landed(gate.NO_GIT) or os.environ.get("BASH_ENV") or os.environ.get("ENV"):
            return no + "its shell would read a startup file first (ZDOTDIR, BASH_ENV or ENV is not the launcher's)"
        if os.path.basename(os.environ.get("SHELL") or "sh") not in ("sh", "dash", "bash", "zsh"):
            return no + "its shell would read a startup file first (SHELL is not sh, dash, bash or zsh)"
        words = words[1:]
        names = {words[i][a:b] for i, a, b in gh_policy.file_words(words)}

        def load(name):
            if name == "-":   # nothing is piped into a plain command
                raise OSError("no stdin")
            return gate.take(name, cwd, roots)
        for name in names:   # looked at, not read: a release's asset may be large
            os.close(gate.opened(name, cwd, roots, gate.cap(words)))
        # as if nothing of the run's were in reach: what this refuses, the gate refuses too
        ctx = gh_policy.Context(unattended=True, fenced=False, remote_only=True, own_repo=gate.NOWHERE, own_pr=0,
                                repo=gate.FOLDER, files=frozenset(names))
        verdict = gh_policy.judge(words, ctx, load)
        return None if verdict.words is not None else no + verdict.why
    except Exception as e:  # cq: broad-except a call that cannot be judged stays in the sandbox
        said = str(e) if type(e).__name__ == "Refused" else "it could not be judged (%s)" % type(e).__name__
        return no + said


def as_bare_gh(ev):
    """EV, a bypass call bypass_why() passed, with the gate's path written `gh`, as the guards know the gate's call."""
    call = ev["toolCall"] if isinstance(ev.get("toolCall"), dict) else None
    args = dict(ag_call(ev)[1])
    args["CommandLine"] = "gh" + args["CommandLine"].lstrip()[len(GATE):]
    return dict(ev, toolCall=dict(call, args=args)) if call and isinstance(call.get("args"), dict) else dict(ev, tool_input=args)


@functools.lru_cache(maxsize=None)   # once a process: a patch may name many files
def _nolookup():
    """The core's hooks/nolookup.py (the NAS root, the config dir's `lighthouse/nas`), or None without a core that
    has it: every path is then looked up, as before it."""
    try:
        sys.path.insert(1, os.path.join(os.path.dirname(HERE), "lib"))   # cq: path-load lighthouse's own lib, where find_core sits
        import find_core
        find_core.add()
        import nolookup
        return nolookup
    except Exception:   # cq: broad-except a missing or broken core never stops the adapter
        return None


def in_git_dir(path, cwd="."):
    """True when `path` is `.git` or lies inside a `.git` directory, before or after symlink resolution; under the
    NAS root by its text alone, since a lookup into a wedged share never returns and no budget bounds the adapter."""
    if not isinstance(path, str) or not path:
        return False
    try:
        if "\x00" in path:
            return True
        os.fsencode(path)   # raises on a lone surrogate, never on a real name's non-UTF-8 byte (\udc80-\udcff)
        raw = os.path.expanduser(path)
        norm = os.path.abspath(raw if os.path.isabs(raw) else os.path.join(cwd or ".", raw))
        if "\x00" in norm:
            return True
        os.fsencode(norm)
        if ".git" in os.path.normpath(norm).casefold().split(os.sep):   # a Mac's disk opens `.GIT` too
            return True
        nas = _nolookup()
        if hasattr(nas, "land"):   # every spelling that leads to the root ends in one text, nothing under it looked up
            real = nas.land(norm)[0]
        elif nas is not None and nas.under(norm):   # an older core: the name check above is the verdict
            return False
        else:
            real = os.path.realpath(norm)
    except (OSError, ValueError):   # a NUL or a lone surrogate: fail closed, as an unreadable path does (Apple's 3.9.6 realpath swallows both)
        return True
    return ".git" in os.path.normpath(real).casefold().split(os.sep)


def git_write_deny(cli, ev):
    """Why a file-write call of `cli` into `.git` is denied before the guards run, or None."""
    calls = codex_calls(ev) if cli == "codex" else ag_calls(ev)
    for tool, inp, cwd in calls:
        if tool not in WRITE_TOOLS or not isinstance(inp, dict):
            continue
        for k in ("file_path", "notebook_path", "path"):
            p = inp.get(k)
            if isinstance(p, str) and in_git_dir(p, cwd):
                return f"regatta vendor-hooks: refusing to {tool.lower()} {p!r} inside a .git directory"
    return None


def ag_calls(ev):
    """Antigravity's PreToolUse payload → [(Claude tool, tool_input, cwd)]."""
    name, args = ag_call(ev)
    tool = AG_TOOLS.get(name)
    if not tool:
        return []
    cwd = ag_cwd(ev)
    wd = args.get("Cwd") if isinstance(args.get("Cwd"), str) and args.get("Cwd") else None
    if tool == "Bash":
        return [("Bash", {"command": _text(args.get("CommandLine"))}, _abs(wd, cwd) if wd else cwd)]
    if tool == "Task":
        raw = args.get("Input") if args.get("Input") is not None else args.get("Stdin")
        if str(args.get("Action") or args.get("action") or "").lower() == "send_input" or raw is not None:
            return [("Bash", {"command": _text(raw)}, _abs(wd, cwd) if wd else cwd)]
        return []
    if tool == "Stdin":   # each text argument is shell input; an id, a wait or a flag is not
        return [("Bash", {"command": v}, _abs(wd, cwd) if wd else cwd)
                for k, v in args.items() if k not in AG_STDIN_SKIP and isinstance(v, str) and v]
    paths = ag_paths(args, cwd)
    if tool in ("Glob", "Grep"):
        pattern = str(args.get("Pattern") or args.get("Query") or args.get("pattern") or args.get("query") or "*")
        return [(tool, {"path": p, "pattern": pattern}, cwd) for p in paths or [cwd]]
    return [(tool, {"file_path": p}, cwd) for p in paths]


def session_starts(cli, ev):
    """Where the CLI's session started, from the CLI's own record, never a call's workdir. Codex: this hook's own
    cwd, the turn's cwd Codex launches every hook in (bin/vendor-hooks' launcher never changes it); its event `cwd`
    is the call's workdir since codex-cli 0.166 (hooks/src/events/pre_tool_use.rs at rust-v0.170.0: "The hook
    process still runs in `cwd`", and stdin's `cwd` is `tool_cwd` when the tool names one). Antigravity: every
    local workspace path, else an unattended run's REGATTA_WORKTREE, never this process's cwd (not probed for
    agy; failing closed costs nothing). [] when there is no record: secrets_guard's fence, which judges a vendor call by these
    (`regatta_start`), then counts the session inside no confidential scope."""
    if cli == "codex":
        return [os.getcwd()]
    wp = workspace_paths(ev.get("workspacePaths"))
    if wp:
        return wp
    if os.environ.get("REGATTA_UNATTENDED") and os.environ.get("REGATTA_WORKTREE"):
        return [os.path.abspath(os.path.expanduser(os.environ["REGATTA_WORKTREE"]))]
    return []


def claude_payloads(cli, ev):
    """The Claude-shaped PreToolUse payloads one call of `cli` stands for."""
    calls = codex_calls(ev) if cli == "codex" else ag_calls(ev)
    session = ev.get("session_id") or ev.get("conversationId") or ev.get("sessionId")
    start = session_starts(cli, ev)
    # the session's own workspace, as the CLI gave it (never a call's workdir, which a Codex event's `cwd` is since
    # 0.166: session_starts): secrets_guard's vault wall passes a session whose workspace is in atlas's vault (the
    # owner's choice)
    own = workspace_paths(ev.get("workspacePaths")) if cli == "antigravity" else start
    return [{"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp, "cwd": cwd,
             "session_id": f"{cli}:{session}" if session else cli, "transcript_path": None,
             "regatta_cli": cli, "regatta_start": start, "regatta_workspace": own} for tool, inp, cwd in calls]


# A guard that gave no answer: not there, crashed, out of time. The guards' own entries pass it (they fail
# open, as every hook here does); the trailer, whose rewrite is an allow, rewrites only on a clean pass from
# each guard (the finish review, 2026-10-31: a slow checkpoint read as a pass and carried Codex's allow).
UNKNOWN = "\0unknown"
UNJUDGED = "regatta vendor-hooks: run_command BypassSandbox refused: a guard did not judge it; try again"


def run_guard(guard, payload, timeout=BUDGET):
    """The guard's deny reason for one Claude payload, None for a clean allow (exit 0, no deny), or UNKNOWN for
    anything that is no answer. A guard that is not there is no answer: python's own exit 2 for a missing script
    would read as a deny. Both ends speak UTF-8 whatever the locale: a guard that cannot encode its refusal
    (checkpoint's opens with a sign) crashes, and a crash is an allow."""
    if not os.path.isfile(guard):
        return UNKNOWN
    try:
        p = subprocess.run([sys.executable, guard], input=json.dumps(payload), capture_output=True, encoding="utf-8",
                           errors="replace", timeout=timeout,   # bytes that are no UTF-8 raised ValueError: a crash, so an allow
                           env=dict(os.environ, PYTHONIOENCODING="utf-8:replace"))
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN
    if p.returncode not in (0, 2):
        return UNKNOWN
    if p.returncode == 2:
        return (p.stderr or "").strip() or f"refused by {os.path.basename(guard)}"
    for line in reversed((p.stdout or "").strip().split("\n")):   # splitlines() also cuts at a U+2028 or U+0085 in a refusal
        try:
            out = json.loads(line)
        except ValueError:
            continue
        hso = out.get("hookSpecificOutput") if isinstance(out, dict) else None
        if isinstance(hso, dict) and hso.get("permissionDecision") == "deny":
            return str(hso.get("permissionDecisionReason") or f"refused by {os.path.basename(guard)}")
        if isinstance(out, dict) and out.get("decision") == "block":
            return str(out.get("reason") or f"refused by {os.path.basename(guard)}")
        # checkpoint catches its own crash and says so on exit 0 (`⚠ checkpoint hook failed: …`): no answer
        if isinstance(out, dict) and re.search(r"hook failed", str(out.get("systemMessage") or "")):
            return UNKNOWN
        return None
    return None


def trailer_for(cli, ev):
    name, addr = VENDORS[cli]
    model = ev.get("model") if cli == "codex" else ev.get("modelName")
    model = re.sub(r"[^\w.+ -]", "", model).strip() if isinstance(model, str) and model != "auto" else ""
    return f"Co-Authored-By: {name}{' ' + model if model else ''} <{addr}>"


def simple_commit(command):
    """True when COMMAND is one simple `git commit` and nothing else (the docstring): no operator, redirect,
    subshell, substitution or newline outside quotes, no heredoc, and no Co-Authored-By already."""
    if not isinstance(command, str) or not COMMIT_RE.search(command) or re.search(r"co-authored-by", command, re.I):
        return False
    if "\n" in command or "<<" in command:
        return False
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    # a commit that skips the repo's git hooks gets no trailer, so no allow (the finish review, 2026-10-31):
    # `--no-verify` as git takes it, abbreviated (`--no-veri`), or `-n` in a cluster
    if any((w.startswith("--no-v") and "--no-verify".startswith(w)) or "hookspath" in w.lower()
           or re.match(r"^-[A-Za-z]*n[A-Za-z]*$", w) for w in words):
        return False
    # nor one that sets git config for the call: core.editor, gpg.program, core.fsmonitor and more run a
    # program; only the author's name and address pass (the re-review, 2026-10-31)
    head = words[:words.index("commit")] if "commit" in words else words
    for i, w in enumerate(head):
        if w.startswith("--config-env"):
            return False
        if w == "-c" and i + 1 < len(head) and head[i + 1].split("=", 1)[0].lower() not in ("user.name", "user.email"):
            return False
    return not compound(command)


def compound(command):
    """True when COMMAND holds, outside quotes, an operator, a redirect, a subshell or a backtick, or `$(` or a
    backtick anywhere but inside single quotes. One left-to-right scan: quotes are read in context, so an
    apostrophe inside double quotes opens nothing (two regexes did, and an operator rode along; the finish
    review, 2026-10-31)."""
    state, i = None, 0
    while i < len(command):
        c = command[i]
        if state == "'":
            if c == "'":
                state = None
        elif c == "\\":
            i += 1
        elif c == "`" or command.startswith("$(", i) or command.startswith("${", i):
            return True   # `${…}` too: zsh's `${(e)…}` runs a command (the re-review, 2026-10-31)
        elif state is None and command.startswith("$'", i):
            return True   # ANSI-C quoting, whose `\'` this scan cannot follow: a message needs none
        elif state == '"':
            if c == '"':
                state = None
        elif c in "'\"":
            state = c
        elif c in ";&|<>()\n":
            return True
        i += 1
    return False


def with_trailer(command, trailer):
    """The command with `--trailer` after its `git commit`, or None unless it is one simple commit."""
    if not simple_commit(command):
        return None
    return COMMIT_RE.sub(lambda m: m.group(1) + " --trailer " + shlex.quote(trailer), command, count=1)


def judge(cli, ev, guard, deadline):
    """The first deny reason of GUARD over the payloads one call stands for, None when each passed cleanly, or
    UNKNOWN when one gave no answer; the shared budget spent, the rest is not judged (the docstring)."""
    unknown = False
    for payload in claude_payloads(cli, ev):
        left = deadline - time.monotonic()
        if left < 1:
            sys.stderr.write(f"regatta vendor-hooks: {os.path.basename(guard)} out of time; the rest of this call "
                             "is not judged\n")
            return UNKNOWN
        why = run_guard(guard, payload, timeout=left)
        if why == UNKNOWN:
            unknown = True
        elif why:
            return why
    return UNKNOWN if unknown else None


def judge_all(cli, ev, deadline):
    """judge() of each of GUARDS, run at once, each with the whole deadline: in GUARDS' order. One after another,
    a slow secrets_guard spent the budget checkpoint needed, and checkpoint's deny became an allow (the finish
    review's probe, 2026-10-31: a 60-file apply_patch into the primary checkout, denied by main's one-guard entry,
    allowed by the chain); at once, the wall time is the slower guard's, as with the one-guard entries."""
    def one(g):   # one guard's crash is that guard's no answer, never the call's: the other's deny still stands
        try:
            return judge(cli, ev, g, deadline)
        except Exception:
            return UNKNOWN
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(GUARDS)) as pool:
        return list(pool.map(one, GUARDS))


def chain(cli, ev, deadline):
    """The `guards` entry: every guard of GUARDS (judge_all), the first deny in their order the answer; with none,
    the trailer, which rewrites only when every guard gave a clean pass (a guard with no answer leaves the call
    allowed as it is, but for one that leaves the sandbox)."""
    unknown = False
    for why in judge_all(cli, ev, deadline):
        if why == UNKNOWN:
            unknown = True
        elif why:
            return "deny", why
    if ag_is_bypass(cli, ev):
        return ("deny", UNJUDGED) if unknown else ("allow", None)
    return ("allow", None) if unknown else decide(cli, "trailer", ev, deadline)


def decide(cli, guard, ev, deadline=None):
    """('deny', reason) | ('rewrite', new command — a string, or the argv list with its script replaced) |
    ('allow', None) for one call of `cli`."""
    deadline = time.monotonic() + BUDGET if deadline is None else deadline
    if cli == "antigravity":
        why = ag_unattended_deny(ev)
        if why:
            return ("allow", None) if guard == "trailer" else ("deny", why)
        if ag_is_bypass(cli, ev):
            if guard == "trailer":
                return "allow", None
            ev = as_bare_gh(ev)
    if guard in ENTRIES or os.path.isfile(guard):
        why = git_write_deny(cli, ev)
        if why:
            return ("allow", None) if guard == "trailer" else ("deny", why)
    if guard == "guards":
        return chain(cli, ev, deadline)
    if guard == "trailer":
        ti = ev.get("tool_input") if cli == "codex" and isinstance(ev.get("tool_input"), dict) else {}
        calls = codex_calls(ev) if cli == "codex" else ag_calls(ev)
        typed = ev.get("tool_name") in CODEX_STDIN if cli == "codex" else \
            AG_TOOLS.get(ag_call(ev)[0]) != "Bash"   # text typed into a shell is no command line; the name read as ag_calls reads it
        if typed or not (len(calls) == 1 and calls[0][0] == "Bash"):
            return "allow", None
        new = with_trailer(calls[0][1]["command"], trailer_for(cli, ev))
        if new is None:
            return "allow", None
        rewritten = dict(ev, tool_input=dict(ti, command=new)) if cli == "codex" else \
            dict(ev, toolCall=dict(ev.get("toolCall") or {}, args=dict((ev.get("toolCall") or {}).get("args") or {}, CommandLine=new)))
        if any(why is not None for why in judge_all(cli, rewritten, deadline)):
            return "allow", None   # a guard refuses it or gave no answer: the trailer allows nothing; the call as sent was judged (chain(), or a guard's own entry)
        raw = ti.get("command") if cli == "codex" else (ev.get("toolCall") or {}).get("args", {}).get("CommandLine")
        i = shell_script(raw)
        if i is not None:
            return "rewrite", raw[:i] + [new] + raw[i + 1:]
        return ("rewrite", new) if isinstance(raw, str) else ("allow", None)
    why = judge(cli, ev, guard, deadline)
    if why == UNKNOWN and ag_is_bypass(cli, ev):
        return "deny", UNJUDGED
    return ("deny", why) if why and why != UNKNOWN else ("allow", None)


def answer(cli, ev, verdict, value):
    """What `cli` reads on stdout for a verdict; "" for none."""
    if cli == "codex":
        if verdict == "deny":
            return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                      "permissionDecisionReason": value}}, ensure_ascii=False)
        if verdict == "rewrite":
            ti = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {}
            return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                      "updatedInput": dict(ti, command=value)}}, ensure_ascii=False)
        return ""
    if verdict == "deny":
        return json.dumps({"decision": "deny", "reason": value}, ensure_ascii=False)
    if verdict == "rewrite":   # agy runs an `overwrite` only beside an allow (the docstring)
        return json.dumps({"decision": "allow", "overwrite": {"CommandLine": value}}, ensure_ascii=False)
    return ""   # never "{}": agy denies on it (the docstring)


def main(argv, data):
    if len(argv) != 2 or argv[0] not in CLIS:
        return ""
    cli, guard = argv
    if guard not in ENTRIES and not os.path.isfile(guard):
        sys.stderr.write(f"regatta vendor-hooks: {guard} is no entry form and no guard file, so no guard ran; "
                         "run vendor-hooks apply\n")
    try:
        ev = json.loads(data or "null")
    except ValueError:
        ev = None
    if not isinstance(ev, dict):
        return crashed(argv, data)
    verdict, value = decide(cli, guard, ev)
    out = answer(cli, ev, verdict, value)
    if verdict == "rewrite":   # runs as it is printed: its own bytes as UTF-8, or no rewrite (stdout replaces, for a refusal)
        try:
            return os.fsencode(out).decode("utf-8")
        except ValueError:
            return ""
    return out


def crashed(args, data):
    """What a crash, or an event that does not read, answers: nothing, the CLI's own "carry on", but a deny to a call that
    leaves the sandbox, or that may be one."""
    try:
        out = ag_is_bypass(args[0] if args else "", dict(json.loads(data)))
    except BaseException:  # cq: broad-except unread, so it may be one
        out = args[:1] == ["antigravity"] and bool(os.environ.get("REGATTA_UNATTENDED")) and "ypass" in str(data)
    return json.dumps({"decision": "deny", "reason": UNJUDGED}) if out else ""


if __name__ == "__main__":
    args, data = sys.argv[1:], ""
    try:   # in a locale that is not UTF-8, a path's bytes failed the read, or a refusal the write: an allow
        # the file system's own encoding, so a guard looks up the very bytes the tool will open
        sys.stdin.reconfigure(encoding=sys.getfilesystemencoding(), errors="surrogateescape")
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        data = sys.stdin.read()
        out = main(args, data)
    except BaseException:   # fail open: the CLI's own "carry on", an empty stdout for both; crashed() has the one exception
        out = crashed(args, data)
    if out:
        sys.stdout.write(out + "\n")
    sys.exit(0)
