#!/usr/bin/env python3
"""secrets_guard — Drive's _secrets folder is closed to agents: no reads, no writes; links allowed.

Since 2026-10-18 the vaults' `_contacts` the same way (docs/record/work-contacts-2026-10-18.md): work
contact books, third parties' phone numbers, read by the messaging tool in its own process.

The owner, 2026-09-25: read-only at first, then "agents don't need reads in secrets either. They
are passed via .env to whichever apps need them … But agents should be able to symlink to them."

A PreToolUse hook on Read|Grep|Glob and Edit|Write|NotebookEdit|Bash, installed user-wide (the
overlay's `bootstrap.sh --hooks`, or this plugin's hooks.json). The folder holds every repo's
`.env`, and a repo's `.env` is a symlink into it (the home repo's docs/secrets-2026-09-24.md).
Apps read their values themselves through that link — `python3 scripts/ha.py …` never names the
file, so it is never stopped here. Values go in by the owner's hand. The local key copy
`regatta/jev.env` and its `.jev.env.*.tmp` files in the config dir are closed too.

Which folders: `_secrets` and `_contacts` in every Google Drive shared drive this Mac mounts (a
shared drive is a vault when it holds one). Their names, for a path the hook cannot resolve (a
shell variable it never sees), are those shared drives' plus the config dir's `lighthouse/vaults`
(one per line), checked only while at least one such folder is mounted, a NAS root is set or the
budget ran out: otherwise the hook lets everything through, as the files are then not on this Mac
(B9 review). No core is
imported: the guard runs where the regatta core is missing too. The owner's name in the refusals
is the config dir's `regatta/owner` (else "the owner"). The session-start hook's `secrets check --fix` (empty `KEY=` lines) runs as
a hook, not a tool call, so nothing here reaches it.

File tools: Read, Edit, Write, NotebookEdit on a path that resolves into the folder — through
symlinks, so a repo's `.env` counts — and Grep on it or on a folder that holds it. Glob lists
names only and is not matched for these folders (the fence below matches it).

Bash, read from the command text as checkpoint.py's push guard is — it stops accidents, not
intent. Refused: any word, redirection (`<`, `>`), `$(…)` / backtick body, `--opt=value` or
interpreter code (`python3 -c`, `sh -c`, `eval`, a heredoc fed to python / node / a shell)
naming a path that resolves into the folder, with `cd` followed along the command; a
recursive reader or remover (`grep -r`, `rg`, `tar`, `cp -R`, `rm -rf`, `find -exec`) over a
folder that holds it; and `bin/secrets … --fix`. Allowed: `ln -s` (linking to a secret is how
a repo gets its `.env`), `ls`, `stat`, `readlink`, `realpath`, `test` / `[`, `echo`, `printf`,
`git` (it stores a link as a link), `rm` / `mv` / `unlink` of a repo's `.env` link itself, and
a heredoc that is only data (`cat > notes.md <<EOF`, `git commit -F - <<EOF`). Not seen: a
path a program builds at run time or holds in a shell variable the hook never sees (only
`<vault>/_secrets` or `<vault>/_contacts` spelled out is caught then), and a recursive read that follows links
from a repo (`grep -R`, `rg -L`) — plain `grep -r` and rg do not follow them. The real wall
would be the OS (a separate user for agents); there is none today.

Also, since 2026-09-29 (docs/record/machine-settings-2026-09-29.md, D4): Edit, Write, MultiEdit and
NotebookEdit on the live settings.json (the default config dir's, or $CLAUDE_CONFIG_DIR's) are refused, naming
`bin/claude-settings declare` — a change typed into one Mac's file reaches neither git nor the
other Mac. Bash edits pass (`bootstrap.sh --hooks` and `claude-settings apply` are Bash), as
everything here: it stops accidents, not intent.

Also, since 2026-10-16: the Bash commands that take the private-repo gate off sessionpipe or ship
sessions past it (keel's bin/sheep header, R1). The tools are the config dir's `lighthouse/gated-tools`:
its first line the session-sync tool (`sessionpipe` without the key), its second the front end that
runs it (none without one) — below, "the front end". An install or update rewrites every entry ungated,
a bare install backfills 30 days of the private repos' sessions, `replay` re-sends the outbox
(private sessions in it included), `sink add` adds a second sink or tier 3; nothing mechanical
stopped an agent from typing one. The owner runs them in their own terminal, then `sheep gate`. The rule is
fail-closed, not a parse of the command line (the first, positional one missed a dozen shapes
in review): every string in the command is searched — each simple command's words, and, split
again, every quoted word (`ssh host '…'`, `bash -c "…"`, `eval "…"`; `\n` and `\t` in it split
too, as printf's output fed to sh would), every `$(…)` and backtick body outside single quotes
(an apostrophe inside "…" quotes nothing), every `<(…)` / `>(…)`, and every heredoc body — and in
an unquoted heredoc (`<<EOF`, not `<<'EOF'`) the `$(…)` and backticks, whoever reads it. A
`sessionpipe` word (bare, a path ending /sessionpipe, `sessionpipe@…`, a node path into its
package) followed anywhere later in the same simple command by install, update, uninstall,
connect, backfill, replay, `control pair` or `sink add` is denied; so is the front end followed by
`machine on` or `sessions|memory install|backfill|uninstall`. `update` takes no arguments in 0.5.0:
`update off` installs the latest and re-runs install like a bare `update` (cli.js `update()`,
read 2026-10-16). sessionpipe has no help flag (`install --help` installs), so `--help` exempts
only the front end, whose parser honours `-h` anywhere. A simple command that only reads or prints
text may name the words: grep, rg, echo, printf, cat, head, tail, tee, wc, awk, less; sed unless
its script uses GNU's `e` command or `s///e`; git commit / log / show / diff / grep / … (after
`-C`, `-c`, `--git-dir`, `--work-tree`; not with an alias or a `-c` that names a command); gh
unless alias, extension or ssh. So may a script's own arguments and stdin (`python3 bin/memo …`,
`bin/knowledge-commit -m "…"`): a script file's argv is data; `-c` / `-e` code and stdin code
(`python3 -`, a bare `python3`) are searched. Nothing is only reading once anything in the
command is piped (`|`, `|&`) into a shell or into an interpreter reading code from stdin; then
every quoted word is searched as raw text too. Raw text (python, node or perl code) matches only
the verb inside the same string literal as `sessionpipe`, flags allowed between
(`os.system('sessionpipe install')`), or as the next list element (`['sessionpipe', 'install']`) —
not `"sessionpipe" in l and "install" in l`, nor …/sessionpipe/dist/commands/install.js. Not
seen: a command a program builds at run time, or one a script runs from its arguments.

Also, since 2026-10-21 (knowledge-layers S2; the design's D3): the fence. A scope the registry flags
`"confidential": true` is closed to every session that started outside it (the fence section says how
that is read; a `cd` in or out changes nothing for a Claude Code session) — its checkouts and their
worktrees, its transcripts folder, each login's session folder for them (`projects/<slug>/`: the
session transcripts and the memory dir both), the paths the core's scope_paths() names, mirrored here
in the stdlib. Read, Edit, Write, NotebookEdit and Grep as above;
Glob when its path is inside or its pattern descends into one; Bash as above, with three changes for
names, not only contents: `ls` and `stat` are refused, a command after a `cd` or `pushd` into the
scope is, and git is judged by the tree it runs in (`-C`, `--git-dir`, `GIT_DIR=`, the cwd) and the
paths a diff, clone, fetch or `--output=` reads, never by its words, as a grep's pattern is text. A
walker (`grep -r`, rg, ag, ack, find, du, tree, `ls -R`) is judged by the folders it walks — its
arguments that exist, else its cwd, unless it reads a pipe — and refused over one that holds the
scope, counting only the scope's folders this Mac has. `mdfind` walks each `-onlyin` folder, else the whole disk. A word the shell would expand
(`<projects>/*/memory`) is expanded here and each match below a fenced folder judged; a match that is
the folder's own name only names it (`ls -d <projects>/*`, `for r in <projects>/*/`, as a Glob of the
repos' names), save for a walker or a plain `ls`. A removed worktree's session folder
(`<slug>--claude-worktrees-<topic>`) is fenced too, and so is each of the scope's trees' scratch
folder, `<tmp>/claude-<uid>/<slug>/` (since 2026-10-29, guard-scratch). A session inside the scope reads it all, and every
open scope stays open. The refusal names the scope and the way out, and appends one line to the log
dir's fence.log (the section's own comment says what it holds; a cwd in a scope's paths is `-`).
Not seen: a path a program builds or a script reads by itself (week-digest, a dream's gather) — the
passes bound those (S4), not this hook; brace expansion and zsh's recursive `**`; a differently cased
path on a case-insensitive disk; a glob's matches past the first 2000; chained `-C`; the body of a
`for` loop over the projects folder and `$(echo <path>)` handed to a reader; listers it does not know
(`fd`); a session folder of a subfolder of a checkout (`<slug>-<sub>`, which a sibling
repo's name would also match), in the login dirs and the temp folder alike; a scratch slug over 200
characters, which Claude Code cuts and hashes; a confidential session's scratch under another
`CLAUDE_CODE_TMPDIR` than this session's (none set here today).

The fence has one door (since 2026-10-31, fence-start-door): an attended session outside a scope may start a run
inside it by exactly two commands, write-in only. Their shape, and fence.log's line, are secrets_door.py's.

Where a scope is confidential, each login's text stores are closed to every session, inside or not (LOGIN_STORES).

The other way (since cr-s2-redo S1, 2026-12-23): a session inside a confidential scope is refused a closed list of
commands that send text out of it. The list, the reader and its accepted misses are secrets_out.py's.

Also, since 2026-10-26 (lighthouse-ops S1; the sense component's D5-A): the config dir's
`lighthouse/guarded-dirs`, absolute local folders (a leading `~` the home folder) closed the way
`_secrets` is, on every platform and whether or not a Drive is mounted — the desk's token dir on the
yard node first among them. The same tools and shapes as above, with its own refusal; a path behind a
variable (any expansion: `$X`, `${X:-…}`, `$(…)`, a backtick body) is caught when it spells the folder's tail after it (the part below the config dir,
else its last two names); the tail alone, a grep pattern or a doc's mention, passes. An accident guard like the rest: the file stays readable by any process of its user.

Also, since 2026-10-29 (vendor-hooks; docs/codex-agy-gaps-2026-10-29.md F2): the coding CLIs' own logins,
closed the way `_secrets` is, to every session, Claude's included — a Claude token login's `.oauth-token`
(`$CLAUDE_CONFIG_DIR`, `.claude` or `.claude-<label>` in the home folder, an Orca Claude profile's
`claude-profiles/*/home`), Codex's `auth.json` in every Codex home
(`$CODEX_HOME`, `~/.codex`, a `~/.codex-<label>` home the account registry names, an Orca Codex login's
`codex-accounts/<id>/home`), and in both the native `~/.gemini` home and `$GEMINI_CLI_HOME` the Gemini CLI's
`oauth_creds.json` and the files agy falls back to when a login outgrows the macOS keychain, where it keeps
them first (its binary, 0.x of 2026-10-30: `authstore.keychainStore`, and the changelog line "such tokens are
now stored in the CLI's private secrets file"): `jetski-standalone-oauth-token`, `mcp_oauth_tokens.json`, `plugin-secrets.json`, and (since 2026-11-26,
telegram-rig S4) telegram-rig's credential files (`telegram-rig/bot.json` and `telegram-rig/api.json`
in the config dir, `telegram-rig/user.session` in the state dir). Since comms S4, the mail rigs'
per-account client and token files, both comms books, proposed contacts and the hash key join
this wall, including confidential accounts' custody files inside their anchor checkout.
Discord rig S2 adds the config dir's discord-rig/bot.json and the channel plugin's .env
under .claude/channels/discord, other Claude homes or DISCORD_STATE_DIR.
A keychain item is out of a file guard's reach; `security find-generic-password -w` is
the road to it, and only an agent's own shell could take it, which no guard here reads (said in the doc). A
spelled path is caught by its shape (CLI_LOGINS_LITERAL) whether or not the file is here; a word the shell
expands (`cat ~/.codex/auth*`, `~/.cod*/*.json`) by its matches; a relative read after `cd` into the home by
the tracked cwd; a recursive reader over a folder that holds one (`cp -R ~/.codex …`) is refused. The CLIs read
their own logins in their own processes (`codex login status`, `account limits`), which this never sees.
Each CLI's own hooks and trust files (Codex's `hooks.json` and `config.toml`, which holds the reviews; agy's
`config/hooks.json`) are closed to a file tool the way the live settings.json is (CLI_HOOKS_REASON): the
entries there are what make that CLI meet these guards, and `vendor-hooks apply` is their writer.

Also, since 2026-11-29 (the home repo's NAS-hang record of 2026-10-11, its D1 A+B): a stuck mount never freezes
the session. On 2026-10-11 one wedged NAS share left every lookup into it asleep in the kernel, this hook's
`realpath` among them, and the session waited on its hook for hours. (A) A path under the NAS root, the config dir's
`lighthouse/nas` as the core's hooks/nolookup.py reads it, is judged by its text and never looked up (no realpath,
stat, glob or git), whether it lies there as typed, by a link that leads there, or only on the way through (nolookup's
walk). A `.env` there is refused by its name, since where it links cannot be seen; any other link there into a
closed folder goes unseen, like the gaps above. Without a core beside this module or in the `home` file's checkout,
(A) is off. (B) The checks run in a forked child under a 5-second budget (the block after config_lines()). Past it
the parent judges the call by its text alone: every path as typed, no glob, git or Drive lookup, a `.env` refused by
its name, the fence's door shut. It says so on stderr and exits without waiting for the child, which may sleep on
until a reboot. Not covered: a tool that then uses the stuck path freezes in the tool instead of here, and wharf's
checkpoint skips (A)'s lookups but has no budget of its own.

The same decisions reach a Codex or Antigravity session through hooks/vendor_hook.py, which turns that CLI's
PreToolUse payload into this one's and this answer into that CLI's (bin/vendor-hooks writes the entries).

Fails open: an error in here lets the call through rather than blocking every tool in every
session. Tests: tests/hooks.sh, "secrets_guard" and "the fence"; tests/parity.sh, each rule per CLI.
"""
from __future__ import annotations

import fnmatch
import functools
import glob
import importlib.util
import io
import itertools
import json
import os
import pwd
import re
import select
import shlex
import subprocess
import sys
import time
from pathlib import Path

DARWIN = sys.platform == "darwin"


def _fold(path: str) -> str:
    """macOS APFS is case-insensitive, so .REGATTA/COMMS.JSON opens .regatta/comms.json."""
    return path.casefold() if DARWIN else path

CONFIG = os.path.expanduser(os.environ.get("REGATTA_CONFIG") or os.path.join("~", ".config", "regatta"))


def _regatta_config():
    return CONFIG if globals().get("TEXT_ONLY") else os.path.expanduser(os.environ.get("REGATTA_CONFIG") or os.path.join("~", ".config", "regatta"))


def _regatta_state():
    return STATE if globals().get("TEXT_ONLY") else os.path.expanduser(os.environ.get("REGATTA_STATE") or os.path.join("~", ".local", "state", "regatta"))


STATE = _regatta_state()


def policy_text(path, encoding="utf-8"):
    return _policy_read(path, encoding, TEXT_ONLY, POLICY, VERDICT_W)


def config_lines(name):
    """The config dir's `<name>`: its non-blank lines, or [] (the core's reader, kept here so the
    guard needs no core)."""
    try:
        return [l.strip() for l in policy_text(os.path.join(CONFIG, name), "utf-8-sig").split("\n") if l.strip()]
    except (OSError, UnicodeDecodeError):
        return []


# ---- a stuck mount never freezes the session (the home repo's NAS-hang record of 2026-10-11, its D1 A+B) ----
# B: run as the hook, this file forks here, before anything below it looks at the disk (the Drive glob and the
# guarded dirs' real paths at import, every check after), and the child does all of it with the session's pipes
# out of reach: its stdin, stdout and stderr are /dev/null and it sends its verdict up a pipe. The parent waits
# the budget and relays the verdict. Past it, it stops the child without waiting (secrets_policy's stop) and judges
# the call by the text alone (TEXT_ONLY: nothing is looked up, a `.env` is refused by its name), saying so on stderr.
# A fork that fails checks in place, unbounded, as before B. An import (the tests, vendor_hook's parity) never forks.
# The budget, the relay and the stop live in secrets_policy, loaded before the fork from this file's own folder.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # cq: path-load own stdlib helpers beside the guard
from secrets_policy import budget, complete as _complete, relay as _relay, stop as _stop  # noqa: E402 — stdlib, before the fork


def _gate() -> tuple:
    """(stdin's text, the verdict pipe's write end in the child or None, whether to judge by the text alone). The child
    returns at once and goes on with the rest of this file; the parent ends in _relay, or returns past the budget."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # a refusal that cannot be encoded reads as an allow
    try:
        sys.stdin.reconfigure(encoding=sys.getfilesystemencoding(), errors="surrogateescape")   # a path's own bytes
        raw = sys.stdin.read()
    except (OSError, ValueError):   # fails open, as main's own read always did
        sys.exit(0)
    global PARENT, STARTED
    PARENT, STARTED = os.getpid(), time.monotonic()
    try:
        r, w = os.pipe()
        pid = os.fork()
    except OSError:   # out of processes (abandoned children pile up): check in place, as before
        return raw, None, False
    if pid == 0:
        os.setpgid(0, 0)   # its own group, so _stop reaches the git it waits on
        os.close(r)
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
        os.closerange(3, w)
        os.closerange(w + 1, 1024)
        sys.stdout = io.StringIO()   # what main prints, sent up `w` at the end
        return raw, w, False
    os.close(w)
    limit = budget()
    deadline, got, verdict = time.monotonic() + limit, b"", b""
    while True:
        left = deadline - time.monotonic()
        if left <= 0 or not select.select([r], [], [], left)[0]:
            break
        chunk = os.read(r, 65536)
        if not chunk:   # the child is done: its verdict, or nothing, an allow
            _relay(verdict or got, pid)
        got += chunk
        while b"\n" in got:
            line, got = got.split(b"\n", 1)
            try:
                record = json.loads(line)
                key, value = record["_policy"]
            except (ValueError, TypeError, KeyError):   # the verdict, sent before its fence.log line: kept until EOF
                verdict = verdict or line + b"\n"
                continue
            POLICY[key] = value
    if verdict or (got and _complete(got)):   # it had decided: a deny a stalled fence.log write never undoes
        _relay(verdict or got, pid)
    os.close(r)   # a verdict later than this fails EPIPE in the child, which then logs nothing
    _stop(pid)
    sys.stderr.write("secrets_guard: the checks took over %gs (a stuck mount?); judged by the text alone\n" % limit)
    return raw, None, True


PARENT = STARTED = None   # the process that forked the checks (fence_log asks), and when (secrets_out's probes end before it gives up)
POLICY = {}   # completed policy reads from the child; fallback never reopens their sources
RAW, VERDICT_W, TEXT_ONLY = _gate() if __name__ == "__main__" else (None, None, False)


# Import after the fork so loading the parser is inside the checks' wall budget.
from secrets_shell import (  # noqa: E402 — load the parser inside the supervised child
    HEREDOC as HEREDOC, WRAPPERS, _PRINTF_SPEC as _PRINTF_SPEC,
    _QUOTED_PUNCT as _QUOTED_PUNCT, _Quoted,
    _XARGS_LONG as _XARGS_LONG, _XARGS_LONG_VALUE as _XARGS_LONG_VALUE,
    _XARGS_OPTIONAL as _XARGS_OPTIONAL, _XARGS_VALUE as _XARGS_VALUE,
    INTERP_VALUE_OPTS as INTERP_VALUE_OPTS, _interp_args, _sed_execs, _strip_redirects,
    _exec_harmless, _filter_pos_args, _find_depth, _prep_shell as _prep_shell, _printf_words, _unwrap_xargs,
    blank_single_quoted, is_redirect, segments, segments_with_seps, split_heredocs,
    unquoted_newlines_to_semicolons as unquoted_newlines_to_semicolons, verb_of,
)
from secrets_policy import read_policy as _policy_read, remember as _remember, expand_home as _expand_home, snapshot as _snapshot, worktrees as _worktrees, home_prefixes as _home_prefixes, resolved as _resolved, value_road as _value_road, _rg_reads_git_dir  # noqa: E402 — supervised policy readers


def expanduser(path):
    return _expand_home(path, POLICY, VERDICT_W, TEXT_ONLY)


if VERDICT_W is not None:   # retain every small policy file before discovery (the Drive glob) or a stall can block
    for _p in [os.environ.get("CLAUDE_REPOS_JSON") or os.path.join(CONFIG, "wharf", "repos.json"),
               os.environ.get("ACCOUNTS_FILE") or os.path.join(CONFIG, "lighthouse", "accounts.json"),
               os.environ.get("ACCOUNT_ORCA_FILE") or str(Path.home() / ".claude" / "account-orca.json")] + [
               os.path.join(CONFIG, k) for k in ("regatta/owner", "home", "lighthouse/vaults", "lighthouse/gated-tools",
                                                 "lighthouse/guarded-dirs", "regatta/projects", "regatta/log-dir")]:
        try:
            policy_text(_p, "utf-8-sig" if _p.startswith(CONFIG + os.sep) and not _p.endswith(".json") else "utf-8")
        except (OSError, ValueError):
            pass


OWNER = (config_lines("regatta/owner") or ["the owner"])[0]
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # this module, for claude-settings' path


def _nolookup() -> object:
    """A: the core's hooks/nolookup.py (the NAS root, the config dir's `lighthouse/nas`), loaded by its path from the
    core beside this module, else the `home` file's checkout. None without a core: the guard runs there too, and B
    still bounds its lookups. Not needed once the budget ran out, when nothing is looked up."""
    if TEXT_ONLY:
        return None
    for d in [os.path.join(os.path.dirname(TOOLS), "regatta")] + [
            os.path.join(expanduser(h), "modules", "regatta") for h in config_lines("home")[:1]]:
        f = os.path.join(d, "hooks", "nolookup.py")
        if os.path.isfile(f):
            try:
                spec = importlib.util.spec_from_file_location("secrets_guard_nolookup", f)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)   # cq: path-load the core's stdlib nolookup, by its path
                return mod
            except Exception:   # cq: broad-except a broken core never stops the guard
                return None
    return None


NAS = _nolookup()


def _walked(p: "str | os.PathLike") -> tuple:
    """(the text the guard may look up for `p`, None where it may not; the text `p` is judged by then), by the core's
    walk. Past the budget every path is its typed text; an older core, without `land`, keeps main's `under` and `fold`."""
    if TEXT_ONLY:
        return None, os.path.normpath(p)
    if NAS is None:
        return os.fspath(p), None
    if hasattr(NAS, "land"):
        return NAS.walk(p)
    return (NAS.fold(p, os.path.realpath) if NAS.under(p) else os.fspath(p)), os.path.normpath(p)


def look_form(p: "str | os.PathLike") -> "str | None":
    """The text the guard may stat, realpath, glob or run git on for path `p`: `p` itself off the NAS root, the rest
    after its last passage where it only passes through, None where it ends there and once the budget ran out."""
    return _walked(p)[0]


def may_look(p: "str | os.PathLike") -> bool:
    """The guard may look up path text `p`, or its folded form (look_form)."""
    return look_form(p) is not None


def real(p: "str | os.PathLike") -> str:
    """The real path where the guard may look, else the text, normalised."""
    if not TEXT_ONLY and hasattr(NAS, "land"):
        return NAS.land(p)[0]
    f, text = _walked(p)
    return os.path.realpath(f) if f is not None else text


def on_nas(p: str) -> bool:
    """`p`, as typed, ends under the NAS root (may_look() can also refuse one that ends elsewhere, past a link loop)."""
    if TEXT_ONLY or NAS is None:
        return False
    return NAS.land(p)[1] if hasattr(NAS, "land") else NAS.under(real(p))


def passed(p: "str | os.PathLike") -> bool:
    """The walk met the NAS root on `p`'s way, wherever it ends: a link there is never followed, so the text proves nothing."""
    return hasattr(NAS, "land") and not TEXT_ONLY and look_form(p) != os.fspath(p)


def there(p: str) -> bool:
    """os.path.lexists where the guard may look; a path it may not look up counts as there."""
    f = look_form(p)
    return os.path.lexists(f) if f is not None else True


def _pattern(look: str, typed: str) -> str:
    """The pattern to glob for `typed`: `look`, the text to look up for it, starts with the real name of the folder the
    walk came out in, whose `[` or `*` is no wildcard."""
    if not hasattr(NAS, "land"):   # an older core's fold keeps every part as typed
        return look
    a, b, n = look.split(os.sep), [x for x in typed.split(os.sep) if x not in ("", ".")], 0
    while n < min(len(a), len(b)) and a[-1 - n] in (b[-1 - n], _plain(b[-1 - n])):
        n += 1
    return os.sep.join([glob.escape(x) for x in a[:len(a) - n]] + b[len(b) - n:])


def _plain(pattern: str) -> str:
    return re.sub(r"\[([*?[])\]", r"\1", pattern)   # glob.escape undone: the walk reads names


def globbed(pattern: str) -> list:
    """glob.glob where the guard may look, else no matches."""
    f = look_form(_plain(pattern))
    return [] if f is None else glob.glob(pattern if f == _plain(pattern) else _pattern(f, pattern))
REASON = ("⛔ Drive's _secrets folder is closed to agents — no reads, no writes ({owner}, "
          "2026-09-25): {what}. Apps read their values themselves through the repo's .env "
          "link: run the app, don't open the file. Linking to it is fine (`ln -s`), and so are "
          "`ls`, `stat`, `readlink` and `test`. A value goes in by {owner}'s hand: {road} "
          "The _contacts folder (work contact books, phone numbers) is closed "
          "the same way: the messaging tool that owns the books lists names and sends, and a "
          "number goes in by its own add verb or {owner}'s hand. Don't retry in another shape.")
SETTINGS_REASON = ("⛔ {tool} of the live settings.json is refused: that file is applied from the declared "
                   "settings on every Mac (docs/record/machine-settings-2026-09-29.md). Record the change "
                   "with `{cs} declare [--host <this host>] <key> <json>` "
                   "(or `deny-mcp \"<server>\"`); it is reviewed, launches, and `claude-settings apply` puts it "
                   "here. A key it does not manage (model, theme, env): tell {owner} which and why.")
# The folder's own name, for a path the hook cannot resolve (a shell variable it never sees).
# Not bare `_secrets`: that refused a test fixture's `$SGV/_secrets` on its first day.
# More than one vault since 2026-10-05: one the owner's alone, one shared with a collaborator.
# _contacts (2026-10-18, docs/record/work-contacts-2026-10-18.md): third parties' phone numbers, read by
# the messaging tool in its own process, never by an agent's tool — a Read would put a colleague's
# number in a transcript, on any login, the employer seats included.
FOLDERS = ("_secrets", "_contacts")
DRIVE_GLOB = os.path.join(expanduser("~"), "Library", "CloudStorage", "GoogleDrive-*", "Shared drives", "*")


@_snapshot(lambda: (POLICY, VERDICT_W, TEXT_ONLY))   # past the budget the walls keep the drives the child found
def mounted():
    """The guarded folders on this Mac's Drive: each shared drive's `_secrets` and `_contacts`."""
    return [d for f in FOLDERS for d in globbed(os.path.join(DRIVE_GLOB, f))]


VAULTS = sorted(set(config_lines("lighthouse/vaults")) | {os.path.basename(os.path.dirname(d)) for d in mounted()})
LITERAL = re.compile(r"(^|/)(%s)/(%s)(/|$)" % ("|".join(map(re.escape, VAULTS)), "|".join(FOLDERS))) if VAULTS else None
CANDIDATE = re.compile(r"[^\s'\"()\[\]{},;=<>|&`]*(?:\.env|_secrets|_contacts)[^\s'\"()\[\]{},;=<>|&`]*")
SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
# Never open a file's content: metadata, printing a word, and git (it stores a link as a link).
HARMLESS = {"ls", "stat", "readlink", "realpath", "test", "[", "echo", "printf", "git"}
LINK_ITSELF = {"rm", "unlink", "rmdir", "mv"}
RECURSIVE = {"grep", "egrep", "fgrep", "rg", "ag", "ack", "tar", "zip", "rsync", "cp", "ditto",
             "scp", "rm", "mv", "chmod", "chown"}
INTERPRETER = re.compile(r"^(python[0-9.]*|node|deno|bun|ruby|perl|php|osascript)$")
SHELL = {"sh", "bash", "zsh"}
# sessionpipe's verbs that ungate its hooks or ship past the gate, and the front end's that run them
# (module docstring, 2026-10-16). `control pair` is `connect`'s second half; `memory install` moves
# the hooks to sessionpipe as `sessions install` does.
GATED = config_lines("lighthouse/gated-tools")
DAEMON = GATED[0] if GATED else "sessionpipe"   # the session-sync tool
FRONT = GATED[1] if len(GATED) > 1 else None     # the front end that runs it, if any
SESSIONPIPE_VERBS = {("install",), ("update",), ("uninstall",), ("connect",), ("backfill",), ("replay",),
                     ("control", "pair"), ("sink", "add")}
FRONT_VERBS = {("machine", "on")} | {(a, b) for a in ("sessions", "memory") for b in ("install", "backfill", "uninstall")}
# Words in front of a simple command's own command word.
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "case"}
# Command words whose simple command only reads or prints text (sed, git and gh by what they run).
READERS = {"grep", "egrep", "fgrep", "rg", "ag", "ack", "echo", "printf", "cat", "head", "tail", "tee",
           "wc", "awk", "less", "more"}
GIT_READS = {"commit", "log", "show", "diff", "grep", "status", "add", "blame", "tag", "notes"}
# git's options that take the next word as their value, in front of the subcommand.
GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
# A `git -c key=value` that runs something: an alias, a pager, an editor, a helper (case-folded).
GIT_RUNS = re.compile(r"alias\.|pager|editor|sshcommand|hookspath|fsmonitor|textconv|command|helper|program|!")
# gh's subcommands that run local code: aliases (`!…` runs a shell), extensions, ssh.
GH_RUNS = {"alias", "extension", "ext", "ssh"}
# Where a command word that is a path is a system tool, not a script whose argv is data.
SYSTEM_DIRS = ("/bin/", "/sbin/", "/usr/", "/opt/homebrew/", "/Library/", "/System/")
# Tools that run their arguments as a command, wherever they are installed.
RUNNERS = {"ssh", "env", "sudo", "su", "xargs", "timeout", "nohup", "watch", "script", "flock", "parallel",
           "caffeinate", "npx", "npm", "pnpm", "yarn", "bunx", "eval", "exec", "nice", "time", "command"}
# Raw-text search for code a shell does not split (python / node heredocs, -c strings, anything
# piped into an interpreter). The verb must sit in the same string literal as the tool, flags
# allowed between (`'sessionpipe --config x install'`), or be the next list element
# (`['sessionpipe', 'install']`), so `"sessionpipe" in l and "install" in l` and
# …/sessionpipe/dist/commands/install.js pass (review S3, 2026-10-16). No exception for
# `update off`: 0.5.0's update ignores its arguments.
_TOOLWORD = r"\b%s(?:@[^\s'\"]*|/(?:dist|bin|lib)/[^\s'\"]*)?"   # %s: re.escape()d
_FLAGS = r"(?:[ \t]+-[^\s'\"]*(?:[ \t]+[^\s'\"-][^\s'\"]*)?)*"
_LIST_FLAGS = r"(?:['\"]\s*,\s*['\"]-[^'\"]*)*"
_NEXT = r"['\"]\s*,\s*['\"]"


def _raw_pattern(tool, verbs):
    """`tool`, then one of `verbs` (each a list of words) in the same literal or the next element."""
    inline = "|".join(r"[ \t]+".join(v) for v in verbs)
    listed = "|".join(_NEXT.join(v) for v in verbs)
    return re.compile(r"%s(?:%s[ \t]+(?:%s)(?![\w-])|%s%s(?:%s)['\"])"
                      % (_TOOLWORD % re.escape(tool), _FLAGS, inline, _LIST_FLAGS, _NEXT, listed))


RAW_SP = _raw_pattern(DAEMON, [["install"], ["update"], ["uninstall"], ["connect"], ["backfill"],
                                      ["replay"], ["control", "pair"], ["sink", "add"]])
RAW_SS = FRONT and _raw_pattern(FRONT, [["machine", "on"]] + [[a, b] for a in ("sessions", "memory")
                                                            for b in ("install", "backfill", "uninstall")])
GATED_RE = re.compile("|".join(re.escape(x) for x in (DAEMON, FRONT) if x))
SESSIONPIPE_REASON = ("⛔ `{what}` takes the private-repo gate off sessionpipe's hooks or ships sessions past it "
                      "(an install or update rewrites every entry ungated; a bare install backfills 30 days, "
                      "the private repos' included; replay re-sends the outbox — keel's bin/sheep header). "
                      "{owner} runs sessionpipe's install, update, uninstall, connect, backfill, replay and sink add, "
                      "and `{front} machine on`, in {owner}'s own terminal, then `{sheep} gate` "
                      "at once. sessionpipe has no help flag (`install --help` installs; `sessionpipe` with no verb "
                      "prints its help), and `update` ignores its arguments (`update off` installs the latest and "
                      "re-runs install). Read-only verbs pass (`sessionpipe status`, `doctor`, `wait`, `control "
                      "status`); `{sheep} check` says where things stand. Only naming it (a "
                      "commit message, PR body, bulletin line)? Pass the text from a file (`git commit -F <file>`, "
                      "a pull request's body `--body-file <file>`: /finish in a workflow repo, "
                      "wharf's `reviewed` elsewhere).")


def secrets_dirs():
    override = os.environ.get("SECRETS_GUARD_DIR")   # the tests
    return [real(d) for d in ([override] if override else mounted())]


# `lighthouse/guarded-dirs` (the docstring): absolute after `~`; a relative line would name a different
# folder from every cwd, so it is dropped rather than guessed
GUARDED = [real(p) for p in (expanduser(l) for l in config_lines("lighthouse/guarded-dirs"))
           if os.path.isabs(p)]
GUARDED_REASON = ("⛔ {what}: that folder is closed to agents (the config dir's `lighthouse/guarded-dirs`) — a "
                  "credential only its own job reads, the operations desk's token among them ({owner}'s D5-A, "
                  "2026-10-26). Run the job that reads it; a value goes in by {owner}'s hand, over ssh. "
                  "`ls`, `stat` and `test` are fine. Don't retry in another shape.")


def _tail(d):
    """The part of a guarded folder a command behind a variable still spells: below the config dir
    (`lighthouse/secrets`), else its last two names."""
    cfg = real(CONFIG)
    if d.startswith(cfg + os.sep):
        return d[len(cfg) + 1:]
    return os.sep.join(d.split(os.sep)[-2:])


def guarded_rules():
    if not GUARDED:
        return None
    tails = sorted({_tail(d) for d in GUARDED})
    # behind a variable only (`$X/lighthouse/secrets/…`): a bare `lighthouse/secrets` is the key's name
    # in a grep pattern or a doc, which the landing review found refused (a path that resolves is
    # judged by inside() as it is). Any expansion counts as the variable: `${X:-~/…}`, `$(…)` and a
    # backtick body read the file too (the second landing review); the word is judged alone, so an
    # unquoted body with a space reaches here as its last part (`config-dir`/…`), and shlex splits an
    # unquoted `$(…)` at its parentheses, leaving `/lighthouse/secrets/…`: a word that starts with the tail
    literal = re.compile(r"(?:(?:\$(?:\{[^}]*\}|[A-Za-z_][A-Za-z0-9_]*)|[^\s`]*`|[^\s()]*\))/(?:[^\s'\"]*/)?|^/)(%s)(/|$)"
                         % "|".join(map(re.escape, tails)))
    names = sorted({os.path.basename(d) for d in GUARDED})
    candidate = re.compile(r"[^\s'\"()\[\]{},;=<>|&`]*(?:%s)[^\s'\"()\[\]{},;=<>|&`]*" % "|".join(map(re.escape, names)))
    return Rules(GUARDED, literal, candidate, HARMLESS)


# The other CLIs' logins and rig credentials (the docstring): the files this Mac has, real paths, for a
# recursive reader's holds() and a link's resolve; the literal catches the same files spelled, here or not,
# behind a variable included (`$CODEX_HOME/auth.json`, `$REGATTA_CONFIG/telegram-rig/bot.json`,
# `$REGATTA_STATE/telegram-rig/user.session`), and an Orca Codex login's home by its folder's shape.
AG_LOGINS = ("oauth_creds.json", "jetski-standalone-oauth-token", "antigravity-oauth-token", "mcp_oauth_tokens.json", "plugin-secrets.json")
TG_CONFIG_LOGINS = ("bot.json", "api.json")
TG_STATE_LOGINS = ("user.session",)
_AG_NAMES = "|".join(re.escape(n) for n in AG_LOGINS)
_TG_CFG_NAMES = "|".join(re.escape(n) for n in TG_CONFIG_LOGINS)
_TG_STATE_NAMES = "|".join(re.escape(n) for n in TG_STATE_LOGINS)
_RIG_CFG_PREFIXES = "|".join(dict.fromkeys([
    r"\.config/regatta",
    r"\$\{?REGATTA_CONFIG(?::-[^}\s'\"]*)?\}?",
    re.escape(os.path.normpath(CONFIG)),
    re.escape(real(CONFIG)),
]))
_RIG_STATE_PREFIXES = "|".join(dict.fromkeys([
    r"\.local/state/regatta",
    r"\$\{?REGATTA_STATE(?::-[^}\s'\"]*)?\}?",
    re.escape(os.path.normpath(STATE)),
    re.escape(real(STATE)),
]))
MAIL_RIGS = ("gmail-rig", "outlook-rig")
_MAIL_RIG = r"(?:gmail-rig|outlook-rig)/[^/\s'\"]+"
_MAIL_CLIENT = r"(?:client\.json|\.client\.json\.[^/\s'\"]+\.tmp)"
_MAIL_TOKEN = r"(?:token\.json|\.token\.json\.[^/\s'\"]+\.tmp)"
_COMMS_STATE = r"comms/(?:[^/\s'\"]+/proposals\.json|salt)"
_DISCORD_CHANNEL_DIRS = ([expanduser(os.environ["DISCORD_STATE_DIR"])]
                         if os.environ.get("DISCORD_STATE_DIR") else [])
if os.environ.get("CLAUDE_CONFIG_DIR"):
    _DISCORD_CHANNEL_DIRS.append(os.path.join(expanduser(os.environ["CLAUDE_CONFIG_DIR"]), "channels", "discord"))
_DISCORD_STATE_PREFIXES = "|".join(dict.fromkeys([
    r"(?:\.claude[^/\s'\"]*|\$\{?CLAUDE_CONFIG_DIR\}?|claude-profiles/[^/\s'\"]+/home)/channels/discord",
    r"\$\{?DISCORD_STATE_DIR(?::-[^}\s'\"]*)?\}?",
    *[re.escape(resolve(p)) for p in _DISCORD_CHANNEL_DIRS for resolve in (os.path.normpath, real)],
]))
_CLI_FLAGS = re.IGNORECASE if DARWIN else 0
CLI_LOGINS_LITERAL = re.compile(
    r"(?:^|/)(?:(?:\.claude[^/\s'\"]*|\$\{?CLAUDE_CONFIG_DIR\}?|claude-profiles/[^/\s'\"]+/home)/\.oauth-token"
    r"|(?:\.codex[^/\s'\"]*|\$\{?CODEX_HOME\}?|codex-accounts/[^/\s'\"]+/home)/auth\.json"
    r"|(?:\.gemini|\$\{?GEMINI_CLI_HOME\}?)/(?:[^\s'\"]*/)?(?:" + _AG_NAMES + r")"
    r"|(?:" + _DISCORD_STATE_PREFIXES + r")/\.env"
    r"|(?:" + _RIG_CFG_PREFIXES + r")/(?:discord-rig/bot\.json|regatta/(?:jev\.env|\.jev\.env\.[^/\s'\"]+\.tmp)|telegram-rig/(?:" + _TG_CFG_NAMES + r")|"
    + _MAIL_RIG + r"/" + _MAIL_CLIENT + r"|comms/book\.json|state/wharf-runs/idea-grant-key(?:\.[^/\s'\"]+\.tmp)?)"
    r"|(?:" + _RIG_STATE_PREFIXES + r")/(?:telegram-rig/(?:" + _TG_STATE_NAMES + r")|"
    + _MAIL_RIG + r"/" + _MAIL_TOKEN + r"|" + _COMMS_STATE + r")"
    r"|\.regatta/(?:comms\.json|comms-state/(?:" + _MAIL_RIG + r"/(?:" + _MAIL_CLIENT + r"|" + _MAIL_TOKEN + r")|"
    + _COMMS_STATE + r")))(?=$|[\s'\"])",
    _CLI_FLAGS,
)
CLI_LOGINS_CANDIDATE = re.compile(
    r"[^\s'\"()\[\]{},;=<>|&`]*(?:\.oauth-token|auth\.json|" + _AG_NAMES + "|" + _TG_CFG_NAMES + "|" + _TG_STATE_NAMES
    + r"|\.env|client\.json|token\.json|book\.json|comms\.json|proposals\.json|salt|idea-grant-key)[^\s'\"()\[\]{},;=<>|&`]*",
    _CLI_FLAGS,
)
CLI_LOGINS_REASON = ("⛔ {what}: a coding CLI's own login (Claude's .oauth-token, Codex's auth.json, Antigravity's oauth_creds.json and token files, "
                     "telegram-rig's bot.json, api.json and user.session), regatta/jev.env, the queue's idea-grant-key, discord-rig's bot.json or the Discord channel's .env, a mail rig's client or token, "
                     "or comms' book, proposed contacts or hash key is "
                     "closed to agents of every CLI — it is the account itself, and a transcript that holds it "
                     "leaves with the session. The CLI reads it in its own process: `codex login status`, "
                     "`account limits`, `telegram-rig check`. A login goes in by {owner}'s hand (`codex login`, `account-tokens`, "
                     "`telegram-rig bot set`, `api set`, `login`). Only naming the path? A commit message "
                     "passes; for a grep pattern, a PR body or a note, put the text in a file and pass "
                     "the file (`grep -f`, `--body-file`, `git commit -F`). Use the rig's or comms' verbs to work "
                     "with mail and contacts. Don't retry in another shape.")


def registry_homes(provider):
    """Registered custom homes too, without the core or any credential read."""
    homes = set()
    for base in own_homes():
        registry = os.environ.get("ACCOUNTS_FILE") or os.path.join(_regatta_config(), "lighthouse", "accounts.json")
        orca = os.environ.get("ACCOUNT_ORCA_FILE") or os.path.join(base, ".claude", "account-orca.json")
        try:
            rows = json.loads(policy_text(registry)).get("accounts") or []
        except (OSError, ValueError, UnicodeError, AttributeError, RecursionError):
            continue  # the guard's existing literal rules still close conventional login paths
        try:
            synced = json.loads(policy_text(orca))
        except (OSError, ValueError, UnicodeError, RecursionError):
            synced = {}
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or row.get("provider", "claude") != provider:
                continue
            label = row.get("label")
            entry = (synced.get(label) or {}) if isinstance(synced, dict) and isinstance(label, str) else {}
            raw = entry.get("home") if row.get("via") == "orca" and isinstance(entry, dict) else row.get("home")
            if isinstance(raw, str) and raw:
                path = os.path.join(base, raw[2:]) if raw.startswith("~/") else expanduser(raw)
                if os.path.isabs(path):
                    homes.add(path)
    return homes


def claude_homes():
    """Every Claude home this Mac may have whose `.oauth-token` is guarded, without importing the core."""
    homes = registry_homes("claude")
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        homes.add(expanduser(os.environ["CLAUDE_CONFIG_DIR"]))
    for h in own_homes():
        homes.add(os.path.join(h, ".claude"))
        homes |= set(globbed(os.path.join(h, ".claude-*")))
    orca = os.environ.get("ACCOUNT_ORCA_DATA") or os.path.join(expanduser("~"), "Library", "Application Support", "orca")
    homes |= set(globbed(os.path.join(orca, "claude-profiles", "*", "home")))
    return sorted(h for h in homes if h)


def codex_homes():
    """Every Codex home this Mac may have (the docstring); registry homes found by their shape, without the core."""
    home = expanduser("~")
    homes = {os.environ.get("CODEX_HOME") or "", os.path.join(home, ".codex")} | registry_homes("codex")
    homes |= set(globbed(os.path.join(home, ".codex-*")))
    # Orca's own data folder only (lighthouse's `account`, ORCA_DATA): a glob over every app's folder lstat'd
    # TCC-guarded ones on every tool call (the finish review, 2026-10-31); another app's login, spelled, still
    # meets CLI_LOGINS_LITERAL by its `codex-accounts/<id>/home` shape
    orca = os.environ.get("ACCOUNT_ORCA_DATA") or os.path.join(home, "Library", "Application Support", "orca")
    homes |= set(globbed(os.path.join(orca, "codex-accounts", "*", "home")))
    return sorted(h for h in homes if h)


def own_homes():
    """`~` and the user's own home by uid. A Linux agy build turn moves HOME to its scratch box while it runs
    as its builder user (never the node's own, D1-B), whose native sign-in and hooks then sit outside `~` at the
    same uid."""
    homes = [expanduser("~")]
    if TEXT_ONLY:
        return POLICY.get("homes", homes)
    try:
        homes.append(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):
        pass
    homes = [h for i, h in enumerate(homes) if h and h not in homes[:i]]
    _remember(POLICY, VERDICT_W, "homes", homes)
    return homes


def own_login_homes():
    """Each own home's per-login agy homes, `<home>/.regatta-logins/<label>/.gemini` (login_road's node_home): a
    builder with no registry picks from them (agybuild's own-limits walk), so registry_homes never names them there
    (the build review's item 8)."""
    return {g for h in own_homes() for g in globbed(os.path.join(h, ".regatta-logins", "*", ".gemini"))}


def ag_home():
    # Linux agy ignores GEMINI_CLI_HOME; guard its native home and hook file even with an override set.
    return ((None if sys.platform.startswith("linux") else os.environ.get("GEMINI_CLI_HOME"))
            or os.path.join(expanduser("~"), ".gemini"))


def cli_logins():
    """The CLI login files and rig credentials on this Mac (the docstring), real paths: Claude's .oauth-token
    in each Claude home. agy's fallback files sit in its home or a folder or two below it (one per product:
    `antigravity-cli/`, a plugin's own). Gemini CLI still reads GEMINI_CLI_HOME on Linux, where agy reads the
    native home, so both homes are guarded. telegram-rig's bot.json and api.json sit in the config dir and
    user.session in the state dir. The mail rigs and comms use the config/state dirs and confidential scopes'
    anchor checkouts. Discord's bot.json uses the config dir; the channel's .env uses its state-dir
    override or a Claude home, including the native home under a moved HOME. The config dir's
    regatta/jev.env and its .jev.env.*.tmp files are guarded even without Drive."""
    files = [os.path.join(h, ".oauth-token") for h in claude_homes()]
    files += [os.path.join(h, "channels", "discord", ".env") for h in claude_homes()]
    files += [os.path.join(h, ".claude", "channels", "discord", ".env") for h in own_homes()]
    if os.environ.get("DISCORD_STATE_DIR"):
        files.append(os.path.join(expanduser(os.environ["DISCORD_STATE_DIR"]), ".env"))
    files += [os.path.join(h, "auth.json") for h in codex_homes()]
    homes = {os.path.join(h, ".gemini") for h in own_homes()} | {os.environ.get("GEMINI_CLI_HOME") or ag_home()}
    homes |= registry_homes("antigravity") | own_login_homes()
    registered = [os.path.join(h, name) for provider, name in (("claude", ".oauth-token"), ("codex", "auth.json"))
                  for h in registry_homes(provider)]
    registered += [os.path.join(h, "antigravity-cli", "antigravity-oauth-token") for h in registry_homes("antigravity")]
    for ag in homes:
        for n in AG_LOGINS:
            files += [os.path.join(ag, n)] + globbed(os.path.join(ag, "*", n)) + globbed(os.path.join(ag, "*", "*", n))
    for cfg in {_regatta_config()} | {os.path.join(h, ".config", "regatta") for h in own_homes()}:
        files += [os.path.join(cfg, *p) for p in (("state", "wharf-runs", "idea-grant-key"), ("discord-rig", "bot.json"), ("regatta", "jev.env"))]
        files += globbed(os.path.join(glob.escape(cfg), "state", "wharf-runs", "idea-grant-key.*.tmp"))
        files += globbed(os.path.join(glob.escape(cfg), "regatta", ".jev.env.*.tmp"))
        files += [os.path.join(cfg, "telegram-rig", n) for n in TG_CONFIG_LOGINS]
        files += [os.path.join(cfg, "comms", "book.json")]
        files += _mail_logins(cfg, "client.json")
    for st in {_regatta_state()} | {os.path.join(h, ".local", "state", "regatta") for h in own_homes()}:
        files += [os.path.join(st, "telegram-rig", n) for n in TG_STATE_LOGINS]
        files += comms_state_logins(st)
    found = [x for x in files if there(x)] + anchor_logins(as_found=True) + registered
    rows, cli_logins.spelled = _resolved(found, real, TEXT_ONLY)   # spelled: code_hit's, read once this call set it
    return rows


def _anchor_dir_rows(base: str) -> list:
    """Custody file candidates inside one `<anchor>/.regatta/comms-state` root."""
    rows = comms_state_logins(base) + [os.path.join(os.path.dirname(base), "comms.json")]
    rows += _mail_logins(base, "client.json")
    return rows


def _anchor_roots(projects: Path, proj_bases: list) -> list:
    """Candidate anchor checkout roots from the registry unioned with disk `.regatta` globs."""
    roots, seen = [], set()

    def add(p: Path) -> None:
        k = str(p)
        if k not in seen:
            seen.add(k)
            roots.append(p)

    try:
        repos, scopes = _registry()
        for sc in scopes.values():
            try:
                if isinstance(sc, dict) and sc.get("confidential") is True:
                    members = _members(sc, repos)
                    if members:
                        add(projects / members[0])
            except Exception:   # cq: broad-except one scope's failure drops only its rows
                continue
    except Exception:   # cq: broad-except torn registry keeps disk globs below
        repos, scopes = {}, {}
    for base_dir in proj_bases:
        try:
            esc = glob.escape(str(base_dir))
            for reg in globbed(os.path.join(esc, "*", ".regatta")) + globbed(os.path.join(esc, "*", "*", ".regatta")):
                add(Path(reg).parent)
        except Exception:   # cq: broad-except unreadable projects dir skips its glob
            continue
    return roots


def anchor_logins(as_found: bool = False) -> list:
    """Each confidential scope's anchor custody files, real paths (`as_found`: as spelled where found). Unions registry rows with
    `<projects>/*/.regatta` globs so a torn registry never drops existing anchor rows (comms-anchor-walks)."""
    try:
        projects = _path_key("projects", Path.home() / "projects")
    except Exception:   # cq: broad-except unreadable projects key falls back to default home
        projects = Path.home() / "projects"
    proj_bases = [projects] + [Path(h) / "projects" for h in own_homes() if Path(h) / "projects" != projects]
    out = []
    for root in _anchor_roots(projects, proj_bases):
        try:
            rows = _anchor_dir_rows(str(root / ".regatta" / "comms-state"))
            out += [f if as_found else real(f) for f in rows if there(f)]   # as found: no lexical `..` fold before real()
        except Exception:   # cq: broad-except one anchor's failure drops only its rows
            continue
    return list(dict.fromkeys(out))

def _mail_logins(base: str, name: str) -> list:
    return [p for rig in MAIL_RIGS for pattern in (name, f".{name}.*.tmp")
            for p in globbed(os.path.join(glob.escape(base), rig, "*", pattern))]


def comms_state_logins(state: str) -> list:
    """Mail credentials and contact data in either the state dir or a scope's own state root."""
    return ([os.path.join(state, "comms", "salt")]
            + globbed(os.path.join(glob.escape(state), "comms", "*", "proposals.json"))
            + _mail_logins(state, "token.json"))


def cli_logins_rules() -> Rules:
    return Rules(cli_logins(), CLI_LOGINS_LITERAL, CLI_LOGINS_CANDIDATE, HARMLESS, files=True, anchor_grep=True, custody_git=True, spellings=getattr(cli_logins, "spelled", ()))


CLI_HOOKS_REASON = ("⛔ {tool} of {path} is refused: a coding CLI's own hooks and trust file hold the entries that "
                    "make its sessions meet these guards (lighthouse's vendor-hooks). Change them with "
                    "`{vh} apply` (it rewrites ours where they stand), or tell {owner} what should change and why; "
                    "Codex's config.toml (its model, MCP servers, profiles) is {owner}'s to edit at a terminal.")


def cli_hooks_files():
    """Real paths of each CLI's hooks and trust files, there or not (a Write may create one)."""
    out = [os.path.join(h, n) for h in codex_homes() for n in ("hooks.json", "config.toml")]
    agy = {ag_home()} | {os.path.join(h, ".gemini") for h in own_homes()} | registry_homes("antigravity") | own_login_homes()
    out += [os.path.join(g, "config", "hooks.json") for g in agy]
    return {os.path.join(real(os.path.dirname(p)), os.path.basename(p)) for p in out}


class Rules:
    """What one wall refuses: its folders (real paths), the raw-text pattern for a path the hook
    cannot resolve, the token pattern code is judged by, the verbs that never open a file, and —
    the fence only — whether a command after a `cd` into a folder counts as touching it, git
    judged by the tree it runs in and a grep's pattern taken as text."""

    def __init__(self, dirs: list, literal: object, candidate: object, harmless: set,
                 fence: bool = False, files: bool = False, anchor_grep: bool = False,
                 custody_git: bool = False, env_names: bool = False, spellings: tuple | list = (), code: object = None) -> None:
        self.dirs, self.literal, self.candidate, self.harmless, self.fence = dirs, literal, candidate, harmless, fence
        self.spellings = list(spellings)   # code text is matched as text: code_hit also meets entries as found (/var, not /private/var)
        self.code = code   # a files wall's own pattern for code text, where its literal is tied to the word's start
        self.files = files   # the wall's entries are files (the CLI logins): a word the shell expands is judged by its matches
        self.env_names = env_names   # the secrets wall: a `.env` whose link cannot be looked up is refused by its name
        self.anchor_grep = anchor_grep
        # git's own walks (`add -f`, `clean -x`, `diff --no-index`…) judged against the wall: the custody
        # wall's alone; every other wall keeps main's reading of git (the bulletin's tracked file, the
        # guarded and secrets dirs; comms-s5's landing review)
        self.custody_git = custody_git
        self.present = [d for d in dirs if there(d)] if fence or files else dirs
        self.dirs_cmp = [_fold(d) for d in dirs]
        self.present_cmp = [_fold(d) for d in self.present]


# `${CLAUDE_CONFIG_DIR:-<folder>}`, a login's folder as usually spelled: bash_hit judges it as typed and resolved
CONFIG_DIR_DEFAULT = re.compile(r"\$\{CLAUDE_CONFIG_DIR:?-((?:[^{}]|\$\{[^{}]*\})*)\}")


def joined(path: str, cwd: str) -> str:
    """Home and variable expansion relative to cwd; fallback uses completed expansions without lookups."""
    p = expanduser(os.path.expandvars(path))
    return p if os.path.isabs(p) else os.path.join(cwd, p)


# A repo's `.env` and its variants, which may link into the vault; not the `.env.example` beside them
ENV_NAME = re.compile(r"^\.env(?:\.(?!example$)[^/]*)?$")


def resolve(path, cwd, follow=True):
    j = joined(path, cwd)
    # without follow the name is kept as typed, wherever it links, and so is a `/` or `/.` at the end: what lies in the folder
    return real(j) if follow else os.path.join(real(os.path.dirname(j)), os.path.basename(j))


def inside(path: str, cwd: str, r: Rules, follow: bool = True) -> bool:
    if not path:
        return False
    if r.literal and r.literal.search(path):
        return True
    if r.files and _wild(path, cwd):   # `cat ~/.codex/auth*`: each match judged, the file itself included
        found = [_fold(resolve(hit, cwd, follow)) for hit in expand(path, cwd, r.dirs)]
        if any(x == d or x.startswith(d + os.sep) for x in found for d in r.dirs_cmp):   # below: a login's store may be a folder
            return True
    if r.fence and _wild(path, cwd):   # a word the shell expands: `cat <projects>/*/memory/x.md`
        # a match below a fenced folder; the folder's own name is a name, as glob_reaches() lets a Glob
        # of the repos' names pass (`ls -d <projects>/*`, `for r in <projects>/*/`); a walker counts it (fence_hit)
        whole = path == cwd and on_nas(cwd)   # a `cd` by a wildcard left the command in one of the matches: the folder itself counts
        for hit in expand(path, cwd, r.dirs):
            x = _fold(resolve(hit, cwd, follow))
            if any(x.startswith(d + os.sep) or (whole and x == d) for d in r.dirs_cmp):
                return True
    p = resolve(path, cwd, follow)
    if r.env_names and follow and not may_look(joined(path, cwd)) and any(
            ENV_NAME.match(_fold(os.path.basename(x))) for x in (p, path)):   # as it lands, and as typed: a local .env that links in
        return True   # where it links cannot be looked up: a .env is refused by its name (`.ENV` too, on a Mac's disk)
    # A relative filename is still closed before creation, when discovery has no entry for it.
    if r.files and r.literal and r.literal.search(p):
        return True
    fp = _fold(p)
    return any(fp == d or fp.startswith(d + os.sep) for d in r.dirs_cmp)


def holds(path: str, cwd: str, r: Rules) -> bool:
    """path (or glob's matches) is a folder one of the rules' folders sits somewhere under.
    Missing credential paths close direct writes, without treating their parent as holding a credential."""
    targets = expand(path, cwd, r.dirs) if _wild(path, cwd) else [path]
    pool = r.present_cmp if r.fence or r.files else r.dirs_cmp
    for target in targets:
        p = _fold(resolve(target, cwd)).rstrip(os.sep) + os.sep
        if any(d.startswith(p) for d in pool):
            return True
    return False


def _iglob_icase(pat: str) -> list:
    """Case-insensitive glob fallback on APFS where glob.iglob returns [] for `.REG*`."""
    if not DARWIN:
        return []
    need_dir = pat.endswith(os.sep)
    head, parts = ("/", pat.lstrip("/").split("/")) if pat.startswith("/") else (".", pat.split("/"))
    dirs = [head]
    for part in parts:
        if not part or part == ".":
            continue
        nxt, low, has_glob = [], part.casefold(), any(c in part for c in "*?[")
        for d in dirs:
            if part == "..":
                nxt.append(os.path.join(d, ".."))
                continue
            try:
                with os.scandir(d or ".") as it:
                    for ent in it:
                        match = fnmatch.fnmatchcase(ent.name.casefold(), low) if has_glob else ent.name.casefold() == low
                        if match:
                            nxt.append(os.path.join(d, ent.name))
            except OSError:
                continue
            if len(nxt) >= 2000:
                break
        dirs = nxt[:2000]
        if not dirs:
            return []
    return [d + os.sep for d in dirs if os.path.isdir(d)] if need_dir else dirs


# custody files a listing finds, in a folder of any name: a word that ends on one counts under the NAS root, unlisted there
LISTED_LOGINS = ("proposals.json", "token.json", "client.json", ".token.json.x.tmp", ".client.json.x.tmp")


def _wall_hits(text: str, dirs: list) -> list:
    """What a glob under the NAS root could match on the way to, at or below a wall, by the text alone: each wall's own
    parts in place of the word's as far as both go, where every part of the word fits its part of the wall."""
    def fits(x: str, y: str) -> bool:
        try:   # as the shell reads it: no wildcard takes a leading dot, and `[^` is `[!`
            return _fold(y) == _fold(x) or not (y[:1] == "." and x[:1] in "*?[") and fnmatch.fnmatchcase(_fold(y), _fold(x).replace("[^", "[!"))
        except re.error:   # `[z-a]`, on a Python before 3.10
            return True
    a, out = text.split(os.sep), []

    def file(d: str, name: str) -> bool:   # a wall nothing lies below
        return name in ("auth.json", "history.jsonl") + AG_LOGINS or bool(CLI_LOGINS_LITERAL.search(d)) and not any(
            fits(a[-1], n) for n in LISTED_LOGINS)
    for d in dirs:
        b = d.split(os.sep)
        if all(map(fits, a, b)) and not (len(a) > len(b) and file(d, b[-1])):
            out.append((len(a) < len(b), os.sep.join(b[:len(a)] + a[len(b):])))
    return [x for _, x in sorted(out, key=lambda o: o[0])]   # a mere folder above a wall last: a `cd` follows the first


def _wild(word: str, cwd: str) -> bool:
    """The shell expands `word`, or it stands in a folder under the NAS root that a `cd` by a wildcard left open (_entered)."""
    return any(c in word for c in "*?[") or (any(c in cwd for c in "*?[") and on_nas(joined(word, cwd)))


def expand(word: str, cwd: str, dirs: list) -> list:
    """The shell's matches of a word with `*?[` (at most 2000), else the word itself. Under the NAS root, where nothing
    is globbed, those that `dirs`, the asking rules' folders, could give it (_wall_hits)."""
    if not _wild(word, cwd):
        return [word]
    typed = joined(word, cwd)
    pat, text = _walked(typed)
    # the walk drops a `/` or `/.` at the end (and folds a `..`, under the root), which a glob keeps on each match: `mv <match>/`
    ends = ("", ".", "..") if pat is None else ("", ".")
    end = os.sep if pat != typed and hasattr(NAS, "land") and os.path.basename(typed) in ends else ""
    if pat is None:   # no glob under the NAS root, nor past the budget: the word as typed
        return ([h + end for h in _wall_hits(text, dirs)] if passed(typed) else []) or [word]
    pat = pat if pat == typed else _pattern(pat, typed)
    hits = list(itertools.islice(glob.iglob(pat + end), 2000))   # with a `/` behind it, folders alone
    if end and not hits:   # a file's name still counts, as main's text without the `/` had it
        hits = [h + end for h in itertools.islice(glob.iglob(pat), 2000)]
    if DARWIN:
        seen = {_fold(os.path.abspath(h)) for h in hits}
        for h in _iglob_icase(pat + end):
            if len(hits) >= 2000:
                break
            k = _fold(os.path.abspath(h))
            if k not in seen:
                seen.add(k)
                hits.append(h)
    else:
        hits = hits or _iglob_icase(pat + end)
    return hits or [word]


def _entered(word: str, cwd: str, dirs: list) -> str:
    """The folder a `cd` to `word` enters: a wildcard's first match, as the shell takes it. Which of several folders above
    walls comes first under the NAS root cannot be looked up: the word itself then, and what follows is judged by each wall
    it could reach (_wild)."""
    hits = expand(word, cwd, dirs)
    return word if len(set(hits)) > 1 and look_form(joined(word, cwd)) is None else hits[0]


SHELL_OPS = {";", "&", "&&", "|", "||", "|&"}
QUOTED_PARENS = {"(", ")", "<(", ">("}
JOIN_NEVER = {"find", "test", "["}


def code_hit(verb, code, cwd, r, depth):
    """A heredoc body or `-c` string: shell code is judged as a command, other code by the
    paths it names."""
    if verb in SHELL:
        return _parsed_bash_hit(code, cwd, r, depth + 1) if depth < 3 else None
    if r.files:
        # A file wall judges all code text, comments included, without parsing a language.
        # Code punctuation can end a path; an absolute path may start anywhere in code.
        # The shell's literal retains its own boundaries.
        if r.literal:
            pattern = r.literal.pattern.removeprefix(r"(?:^|/)")
            pattern = pattern.replace(r"(?=$|[\s'\"])", r"(?![A-Za-z0-9._-])")
            hit = r.code.search(code) if r.code else re.search(pattern, code, r.literal.flags)
            if hit:
                return f"`{verb}` code that names {hit.group()}"
        homes = _home_prefixes(expanduser("~"), real, TEXT_ONLY)
        for path in list(r.dirs) + r.spellings:
            forms = [path] + [p + os.sep + path[len(h):] for h in homes if path.startswith(h) for p in ("~", "$HOME")]
            for c in forms:
                if c in code:
                    return f"`{verb}` code that names {c}"
    for c in dict.fromkeys(r.candidate.findall(code)):   # each once: a word repeated in a long heredoc spent the budget
        if inside(c, cwd, r):
            return f"`{verb}` code that names {c}"
    return None


GREPS = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}
# git's options that name the tree it runs in: the fence judges git by that tree, not its words,
# so a commit message or a log grep that names a fenced path passes.
GIT_TREE_OPTS = ("-C", "--git-dir", "--work-tree")


# A grep option that carries the pattern, so the first word is a file: `-e x`, `-ex`, `-rnex`,
# `--regexp=x`, `-f list`; and rg's that take none at all (`rg --files <dir>` lists a tree).
GREP_PATTERN_OPT = re.compile(r"^(-[A-Za-z0-9]*[ef]|--regexp(=|$)|--file(=|$))")
GREP_NO_PATTERN = {"--files", "--type-list", "--version", "-V", "--help"}
# The greps that recurse with no -r, and read the cwd when given no path.
WALKS_BY_DEFAULT = {"rg", "ag", "ack"}
# Walkers that walk the cwd when handed no path (find on macOS needs one).
CWD_WALKERS = {"grep", "egrep", "fgrep", "ls", "du", "tree"} | WALKS_BY_DEFAULT
# Copiers walk their sources, never their target (`cp x <projects>/` copies one file in).
COPIERS = {"cp", "ditto", "rsync", "scp"}
RECURSE_FLAG = re.compile(r"^(-[A-Za-z0-9]*[rR]|--recursive$|--dereference-recursive$|--directories=recurse$)")
# Options whose value is the next word, not a path, for every grep-family walker: main's set alone.
# A word skipped here is never judged as a walked folder, so an option that takes no value in some
# walker (grep's `-E`, `--color`, `--context`; ag's and ack's `--color`) must never join it: it would
# swallow the pattern and the folder after it with it (comms-s5's landing review).
WALK_VALUE_OPTS = {"-g", "--glob", "--iglob", "-t", "-T", "--type", "--type-not", "--include", "--exclude",
                   "--exclude-dir", "-f", "--file", "--ignore-file", "-m", "--max-count", "-A", "-B", "-C",
                   "-e", "--regexp", "--max-depth", "-d"}
# rg's further options whose value is the next word; skipped only when the verb is rg.
RG_VALUE_OPTS = {
    "--type-add", "--type-clear", "--exclude-from", "--context", "-j", "--threads", "-M", "--max-columns",
    "--max-filesize", "--binary-files", "-D", "--devices", "--directories", "--color", "--colour",
    "--context-separator", "--field-context-separator", "--field-match-separator", "--path-separator",
    "-E", "--encoding", "--engine", "--hostname-bin", "--pre", "--pre-glob", "--replace", "--sort",
    "--sortr", "--colors", "--label",
}


def _walk_value_opt(verb: str, w: str) -> bool:
    """`w` takes the next word as its value in `verb`."""
    return w in WALK_VALUE_OPTS or (verb == "rg" and (w in RG_VALUE_OPTS or w == "-r"))


def fence_walks(verb, opts):
    """The command walks a tree (so a folder that holds the scope counts as touching it)."""
    if verb in ("grep", "egrep", "fgrep", "rm", "chmod", "chown"):
        return any(RECURSE_FLAG.match(o) for o in opts)
    if verb == "ls":
        return any(re.match(r"^(-[A-Za-z0-9]*R|--recursive$)", o) for o in opts)
    if verb == "cp":
        return any(re.match(r"^(-[A-Za-z0-9]*[rRa]|--recursive$|--archive$)", o) for o in opts)
    return verb in {"find", "du", "tree", "tar", "zip", "ditto", "rsync", "scp"}   # rg, ag, ack: unless they read a pipe


def _tar_members(rest: list, cmd_cwd: str) -> tuple[list[tuple[str, str]], list[str], list[tuple[str, str]], list[str]]:
    """Parse `tar` args, tracking `-C`/`--directory`, `-f`/bundled `-*f` archives and `-T`/`-X` lists."""
    members, archives, list_files, dirs = [], [], [], []
    active, stop_opts, expect = cmd_cwd, False, ""
    for w in rest:
        if expect:
            if expect == "dir":
                active = resolve(w, active)
                dirs.append(active)
            elif expect == "arch":
                archives.append(w)
            elif expect == "list":
                list_files.append((w, active))
            expect = ""
            continue
        if stop_opts:
            members.append((w, active))
            continue
        if w == "--":
            stop_opts = True
        elif w in ("-C", "--directory"):
            expect = "dir"
        elif w.startswith("--directory="):
            active = resolve(w.split("=", 1)[1], active)
            dirs.append(active)
        elif w.startswith("-C") and len(w) > 2:
            active = resolve(w[2:], active)
            dirs.append(active)
        elif w in ("-T", "--files-from", "-X", "--exclude-from"):
            expect = "list"
        elif w.startswith(("--files-from=", "--exclude-from=")):
            list_files.append((w.split("=", 1)[1], active))
        elif w.startswith(("-T", "-X")) and len(w) > 2:
            list_files.append((w[2:], active))
        elif w in ("-f", "--file"):
            expect = "arch"
        elif w.startswith("--file="):
            archives.append(w.split("=", 1)[1])
        elif w.startswith("-") and not w.startswith("--") and "f" in w[1:]:
            fi = w.index("f", 1)
            if fi == len(w) - 1:
                expect = "arch"
            else:
                archives.append(w[fi + 1:])
        elif not w.startswith("-"):
            members.append((w, active))
    return members, archives, list_files, dirs


def _tar_hit(rest: list, cmd_cwd: str, r: Rules) -> str | None:
    """Deny `tar` reading or archiving protected paths under any active `-C`/`--directory`."""
    members, archives, list_files, dirs = _tar_members(rest, cmd_cwd)
    for af in archives:
        if inside(af, cmd_cwd, r):
            return f"`tar` on {af}"
    for lf, lcwd in list_files:
        if inside(lf, cmd_cwd, r) or inside(lf, lcwd, r):
            return f"`tar -T` reading {lf}"
    for d in dirs:
        if inside(d, d, r):
            return f"`tar -C` into {d}"
    for m, mcwd in members:
        items = expand(m, mcwd, r.dirs) if _wild(m, mcwd) else [m]
        for item in items:
            if inside(item, mcwd, r) or holds(item, mcwd, r):
                return f"`tar` over {m}, which holds the folder" if holds(item, mcwd, r) and not inside(item, mcwd, r) else f"`tar` reading {m}"
    if dirs and not members and not list_files:
        for d in dirs:
            if holds(d, d, r):
                return f"`tar` over {d}, which holds the folder"
    return None


def walk_paths(verb: str, rest: list) -> list:
    """The words a walker walks: find's before its expression, else every non-option, non-value word."""
    if verb == "find":
        out = []
        for w in rest:
            if w.startswith(("-", "(", "!")) and w not in ("-H", "-L", "-P"):
                break
            if not w.startswith("-"):
                out.append(w)
        return out
    if verb == "tar":
        return [m for m, _ in _tar_members(rest, ".")[0]]
    out, skip, stop_opts = [], False, False
    for w in rest:
        if skip:
            skip = False
        elif stop_opts:
            out.append(w)
        elif w == "--":
            stop_opts = True
        elif _walk_value_opt(verb, w) or (verb in ("grep", "egrep", "fgrep", "rg") and re.match(r"^-[A-Za-z0-9]*[ef]$", w)):
            skip = True
        elif not w.startswith("-"):
            out.append(w)
    return out


# git's subcommands that read a path or another repository named in their arguments: a diff goes
# --no-index by itself on a path outside the tree; clone, fetch and pull read the repo they name.
GIT_READS_PATHS = {"diff", "clone", "fetch", "pull", "ls-remote", "archive", "hash-object"}
# What a walker's help, version or list run prints: no tree.
NO_WALK = {"--version", "-V", "-h", "--help", "--type-list"}


def fence_hit(verb, rest, args, cwd, r, piped=False):
    """The fence's own reading of one simple command, or (None, args) to go on with: git by the tree
    it runs in and the paths it reads, any other verb by the cwd a `cd` left it in, a grep's first
    word as its pattern, and a walker by the folders it walks — its arguments that exist, else the
    cwd, unless it reads a pipe (review S2, 2026-10-22)."""
    if verb == "git":
        trees = [rest[i + 1] for i, w in enumerate(rest[:-1]) if w in GIT_TREE_OPTS]
        trees += [w.split("=", 1)[1] for w in rest if w.startswith(("--git-dir=", "--work-tree=", "--output="))]
        if GIT_READS_PATHS & set(args[:1] + [a for a in args[:3] if a in GIT_READS_PATHS]):
            trees += [a for a in args[1:] if a not in GIT_READS_PATHS]
        if "grep" in args[:3] and ("--no-index" in rest or "--untracked" in rest):
            trees += [a for a in args if a != "grep"]
        hit = next((t for t in trees for m in expand(t, cwd, r.dirs) if inside(m, cwd, r)), None) or (cwd if inside(cwd, cwd, r) else None)
        return (f"`git` in {hit}" if hit else ""), args
    if verb not in r.harmless and inside(cwd, cwd, r):
        return f"`{verb}` in {cwd}", args
    if verb in r.harmless:   # echo and printf print what a glob expands to: the scope's file names
        hit = next((a for a in args if any(c in a for c in "*?[") and inside(a, cwd, r)), None)
        return (f"`{verb}` of {hit}" if hit else None), args
    if verb == "mdfind" and not TEXT_ONLY:   # Spotlight's index; past the budget only a word that names the scope is refused
        roots = [re.sub(r"^\$(?:PWD\b|\{PWD\})", lambda m: cwd, rest[i + 1]) for i, w in enumerate(rest[:-1]) if w == "-onlyin"] or ["/"]
        # a word that names no folder here (`"$D"`, `$(…)`, a brace set, "") says nothing of where it looks: the whole disk
        roots = [w if w and all(there(resolve(m, cwd)) for m in expand(w, cwd, r.dirs)) else "/" for w in roots]
        hit = next((d for w in roots for d in expand(w, cwd, r.dirs) if inside(d, cwd, r) or holds(d, cwd, r)), None)
        if hit:
            return f"`mdfind` over {hit}, which holds the folder", args
    opts = [w for w in rest if w.startswith("-")]
    if (verb in GREPS and args and not any(GREP_PATTERN_OPT.match(o) for o in opts)
            and not (GREP_NO_PATTERN & set(opts))):
        args = args[1:]   # the pattern: text that may name a path, never a file it opens
    walks = fence_walks(verb, opts) or (verb in WALKS_BY_DEFAULT and not piped and "-" not in rest
                                        and not NO_WALK & set(opts))
    if walks or (verb == "ls" and not any(re.match(r"^-[A-Za-z0-9]*d", o) for o in opts)):
        if verb == "tar":
            thit = _tar_hit(rest, cwd, r)
            if thit:
                return thit, args
            return None, args
        # an option's value (`-g '*.md'`, `-m 5`, `-e x`) is no path: the walked folders are the
        # words that exist, each glob expanded, a copier's sources only; none, and a walker that
        # defaults to it walks the cwd
        words = walk_paths(verb, rest)
        if verb in GREPS and words and not any(GREP_PATTERN_OPT.match(o) for o in opts) and not (GREP_NO_PATTERN & set(opts)):
            words = words[1:]
        if verb in COPIERS:
            words = words[:-1]
        found = [m for a in words for m in expand(a, cwd, r.dirs) if there(resolve(m, cwd))]
        depth = _find_depth(rest) if verb == "find" else None

        def reaches(m):
            if inside(m, cwd, r):
                return True
            if not walks or not holds(m, cwd, r):   # ls: one level
                return False
            if depth is None:
                return True
            base = resolve(m, cwd).rstrip(os.sep)   # `find <dir> -maxdepth N` lists names N levels down
            return any(d.startswith(base + os.sep) and d[len(base) + 1:].count(os.sep) + 1 < depth for d in r.present)
        hit = next((m for m in found if reaches(m)), None)
        if hit:
            return f"`{verb}` over {hit}, which holds the folder", args
        # GNU find with no path walks the cwd (a Linux host; BSD find refuses one), as the other walls judge it
        # a NAS path counts as a folder the walker walks, never as a sign it walks the cwd; past the budget no word
        # counts as one (an unset `$X` the shell drops leaves the walker on the cwd), which fails closed
        if walks and (verb in CWD_WALKERS or (verb == "find" and not words)) and not any(
                on_nas(j) or (may_look(j) and os.path.isdir(real(j)))
                for j in (joined(m, cwd) for m in found)) and holds(cwd, cwd, r):
            return f"`{verb}` over {cwd}, which holds the folder", args
    return None, args


def _step_dir_cmd(verb: str, args: list, cwd: str, stack: list, r: Rules) -> tuple:
    """Update tracked cwd and directory stack for cd, pushd and popd."""
    if verb not in ("cd", "pushd", "popd"):
        return False, cwd
    if verb == "popd":
        return True, (stack.pop() if stack else cwd)
    if not args:
        if verb == "pushd":
            if not stack:
                return True, cwd
            nxt = stack.pop()
            stack.append(cwd)
            return True, nxt
        return True, expanduser("~")
    if verb == "pushd":
        stack.append(cwd)
    target = _entered(args[0], cwd, r.dirs) if (r.fence or r.files) else args[0]
    return True, resolve(target, cwd)


def _unwrap_env(words: list, cmd_cwd: str, r: Rules) -> tuple:
    """Strip `env` and its flags (-C, -u, -i, -S, VAR=VAL), returning (remaining words, updated cwd)."""
    words = words[1:]
    while words:
        w = words[0]
        if w == "--":
            words = words[1:]
            break
        if w in ("-i", "--ignore-environment", "-0", "--null", "-v", "--debug"):
            words = words[1:]
        elif w in ("-C", "--chdir") and len(words) > 1:
            cmd_cwd = resolve(words[1], cmd_cwd)
            words = words[2:]
        elif w.startswith("--chdir="):
            cmd_cwd = resolve(w.split("=", 1)[1], cmd_cwd)
            words = words[1:]
        elif w.startswith("-C") and len(w) > 2:
            cmd_cwd = resolve(w[2:], cmd_cwd)
            words = words[1:]
        elif w in ("-u", "--unset") and len(words) > 1:
            words = words[2:]
        elif w.startswith("--unset=") or (w.startswith("-u") and len(w) > 2):
            words = words[1:]
        elif w in ("-S", "--split-string") and len(words) > 1:
            try:
                split = shlex.split(words[1])
            except ValueError:
                split = words[1].split()
            words = split + words[2:]
        elif w.startswith("--split-string="):
            spec = w.split("=", 1)[1]
            try:
                split = shlex.split(spec)
            except ValueError:
                split = spec.split()
            words = split + words[1:]
        elif re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            m = re.match(r"^(GIT_DIR|GIT_WORK_TREE|GIT_COMMON_DIR)=(.*)$", w)
            if r.fence and m and inside(m.group(2), cmd_cwd, r):
                return words, cmd_cwd
            words = words[1:]
        elif w.startswith("-"):
            words = words[1:]
        else:
            break
    return words, cmd_cwd


def _unwrap_cmd(words: list, cwd: str, r: Rules) -> tuple:
    """Consume assignments and wrappers (`env`, `xargs`, `timeout`, `nice`, `sudo`, etc.) before verb.
    Each `xargs -a` file comes back with the cwd that xargs opens it in: a later `env -C` moves only the
    command (`xargs -a held.dat env -C /tmp cat`, which main denied; findings 4 and 9). The first xargs's words,
    cwd and replacement string come back together: it is the one a pipe or here-string feeds, and a chained
    xargs's own `-I` never names its placeholder (finding 2)."""
    cmd_cwd, via_xargs, arg_files, repl, xwords, xcwd = cwd, False, [], "", [], cwd
    while words:
        w = words[0]
        m = re.match(r"^(GIT_DIR|GIT_WORK_TREE|GIT_COMMON_DIR)=(.*)$", w)
        if m:
            if r.fence and inside(m.group(2), cmd_cwd, r):
                return words, cmd_cwd, via_xargs, arg_files, repl, xwords, xcwd, f"`git` in {m.group(2)}"
            words = words[1:]
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w) or (r.fence and w in KEYWORDS):
            words = words[1:]
            continue
        b = os.path.basename(w)
        if b == "env":
            words, cmd_cwd = _unwrap_env(words, cmd_cwd, r)
        elif b == "xargs":
            words, af, xr = _unwrap_xargs(words)
            arg_files += [(a, cmd_cwd) for a in af]
            if not via_xargs:
                xwords, xcwd, repl = list(words), cmd_cwd, xr
            via_xargs = True
        elif b == "timeout":
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[2:] if words[0] in ("-k", "-s", "--kill-after", "--signal") and len(words) > 1 else words[1:]
            if words and not words[0].startswith("-"):
                words = words[1:]
        elif b == "nice":
            words = words[1:]
            if words and words[0] in ("-n", "--adjustment") and len(words) > 1:
                words = words[2:]
            elif words and (words[0].startswith("--adjustment=") or re.match(r"^-\d+$", words[0])):
                words = words[1:]
        elif b == "sudo":
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[2:] if words[0] in ("-u", "-g", "-C", "-h", "-p", "-r", "-t", "-U") and len(words) > 1 else words[1:]
        elif b == "command":
            words = words[1:]
            if words and any(re.match(r"^-[pvV]+$", x) and ("v" in x or "V" in x) for x in words[:2]):
                return [], cmd_cwd, via_xargs, arg_files, repl, xwords, xcwd, None
            while words and words[0] == "-p":
                words = words[1:]
        elif w in WRAPPERS or b in WRAPPERS:
            words = words[1:]
        else:
            break
    return words, cmd_cwd, via_xargs, arg_files, repl, xwords, xcwd, None


def _git_clean_env(rp: str, *, ceiling: bool = True) -> dict:
    """Clean env for git inspection: strips all GIT_* vars and optionally sets ceiling above rp."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    if ceiling:
        parent = os.path.dirname(real(rp))
        if parent:
            env["GIT_CEILING_DIRECTORIES"] = parent
    return env


def _git_clean_run(args: list, rp: str, stdin_bytes: bytes | None = None, *, ceiling: bool = True) -> subprocess.CompletedProcess | None:
    """Run git in rp with hooks, fsmonitor and custom excludes disabled; ignore lines matched by
    exact case, as ripgrep matches them (a repo's core.ignorecase would let a miscased line pass)."""
    look = look_form(rp)
    if look is None:   # no git under the NAS root, nor past the budget (the callers refuse or allow nothing)
        return None
    cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "core.excludesFile=", "-c", "core.ignorecase=false", "-C", look] + args
    try:
        return subprocess.run(cmd, input=stdin_bytes, capture_output=True, env=_git_clean_env(rp, ceiling=ceiling), timeout=5)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _held_rows_under(rp: str, r: Rules) -> list:
    """Target rows in r.dirs strictly inside resolved directory rp."""
    prefix = _fold(resolve(rp, os.sep if os.path.isabs(rp) else ".")).rstrip(os.sep) + os.sep
    return [d for d in r.dirs if _fold(d).startswith(prefix)]


def _has_unignored_custody(target: str, cwd: str, r: Rules) -> bool:
    """True when target holds custody files that are tracked or not gitignored in its repo."""
    rp = resolve(target, cwd)
    each = [resolve(m, cwd) for m in expand(target, cwd, r.dirs)] if on_nas(joined(target, cwd)) else [rp]
    held = [d for x in each for d in _held_rows_under(x, r)]
    if not held:
        return False
    if not may_look(rp):   # its repo cannot be read (the NAS root, or past the budget): the rows count as unignored
        return True
    top_r = _git_clean_run(["rev-parse", "--show-toplevel"], rp, ceiling=False)
    if top_r is None or top_r.returncode != 0:
        return False
    real_top = real(top_r.stdout.decode("utf-8", "replace").strip())
    rels = []
    for d in held:
        try:
            rel = os.path.relpath(d, real_top).replace(os.sep, "/")
        except ValueError:
            return True
        if rel.startswith(".."):
            return True
        rels.append(rel)
    ls = _git_clean_run(["ls-files", "--cached", "-z"], real_top)
    if ls is None or ls.returncode != 0:
        return True
    want_rels = {_fold(s) for s in rels}
    for entry in ls.stdout.split(b"\0"):
        if entry and _fold(entry.decode("utf-8", "replace").rstrip("/")) in want_rels:
            return True
    ci = _git_clean_run(["check-ignore", "-z", "--stdin"], real_top, b"".join(s.encode("utf-8") + b"\0" for s in rels))
    if ci is None or ci.returncode != 0:
        return True
    ignored = {_fold(x.decode("utf-8", "replace")) for x in ci.stdout.split(b"\0") if x}
    return not want_rels.issubset(ignored)


def _split_git_args(rest: list, cwd: str, r: Rules) -> tuple:
    """Parse git global options (-C, --work-tree, --git-dir) and subcommand options/args."""
    git_cwd, i = cwd, 0
    while i < len(rest):
        w = rest[i]
        if w == "-C" and i + 1 < len(rest):
            git_cwd, i = resolve(rest[i + 1], git_cwd), i + 2
        elif w.startswith("-C") and len(w) > 2:
            git_cwd, i = resolve(w[2:], git_cwd), i + 1
        elif w in ("--work-tree", "--git-dir") and i + 1 < len(rest):
            if w == "--work-tree":
                git_cwd = resolve(rest[i + 1], git_cwd)
            elif inside(rest[i + 1], git_cwd, r):
                return "", git_cwd, [], [], [], f"`git` in {rest[i + 1]}"
            i += 2
        elif w.startswith("--work-tree="):
            git_cwd, i = resolve(w.split("=", 1)[1], git_cwd), i + 1
        elif w.startswith("--git-dir="):
            val = w.split("=", 1)[1]
            if inside(val, git_cwd, r):
                return "", git_cwd, [], [], [], f"`git` in {val}"
            i += 1
        elif w in ("-c", "--exec-path", "--namespace", "--super-prefix") and i + 1 < len(rest):
            i += 2
        elif w.startswith("-"):
            i += 1
        else:
            break
    sub, sub_rest = (rest[i], rest[i + 1:]) if i < len(rest) else ("", [])
    sub_opts, sub_args, file_opts, stop, skip = [], [], [], False, False
    for idx, w in enumerate(sub_rest):
        if skip:
            skip = False
        elif stop:
            sub_args.append(w)
        elif w == "--":
            stop = True
        elif (
            w in ("--file", "--output")
            or (sub != "grep" and re.match(r"^-[A-Za-z0-9]*F$", w))
            or (sub == "grep" and re.match(r"^-[A-Za-z0-9]*f$", w))
        ) and idx + 1 < len(sub_rest):
            file_opts.append(sub_rest[idx + 1])
            sub_opts.append(w)
            skip = True
        elif w.startswith(("--file=", "--output=")):
            file_opts.append(w.split("=", 1)[1])
            sub_opts.append(w)
        elif sub != "grep" and (cf := re.match(r"^-[A-Za-z0-9]*F(.+)$", w)):
            file_opts.append(cf.group(1))
            sub_opts.append(w)
        elif sub == "grep" and (gf := re.match(r"^-[A-Za-z0-9]*f(.+)$", w)):
            file_opts.append(gf.group(1))
            sub_opts.append(w)
        elif sub == "grep" and w in {
            "-A", "--after-context", "-B", "--before-context", "-C", "--context",
            "-m", "--max-count", "--threads", "--max-depth", "-O", "--open-files-in-pager",
        } and idx + 1 < len(sub_rest):
            sub_opts.append(w)
            skip = True
        elif sub == "grep" and (w in ("-e", "--regexp") or re.match(r"^-[A-Za-z0-9]*e$", w)) and idx + 1 < len(sub_rest):
            sub_opts.append(w)
            skip = True
        elif w.startswith("-"):
            sub_opts.append(w)
        else:
            sub_args.append(w)
    return sub, git_cwd, sub_opts, sub_args, file_opts, None


def _implicit_diff_no_index(rp: str, sub_args: list) -> bool:
    """True when `git diff` with 2+ args runs outside a worktree or names an outside path."""
    if len(sub_args) < 2:
        return False
    top = _git_clean_run(["rev-parse", "--show-toplevel"], rp, ceiling=False)
    if top is None or top.returncode != 0:
        return True
    real_top = _fold(real(top.stdout.decode("utf-8", "replace").strip())).rstrip(os.sep)
    for a in sub_args:
        resolved = resolve(a, rp)
        if not may_look(resolved) or os.path.exists(resolved):
            folded = _fold(resolved)
            if folded != real_top and not folded.startswith(real_top + os.sep):
                return True
    return False


def _git_nonfence_hit(rest: list, cwd: str, r: Rules) -> str | None:
    """Deny git commands that clean, stage, read --no-index or read -f/-F custody files."""
    sub, git_cwd, sub_opts, sub_args, file_opts, hit = _split_git_args(rest, cwd, r)
    if hit:
        return hit
    for f in file_opts:
        if sub != "check-ignore" and inside(f, git_cwd, r):
            return f"`git {sub}` reading {f}"
    if sub == "clean":
        force_ign = any(re.match(r"^-[A-Za-z]*[xX]", o) for o in sub_opts)
        for a in (sub_args or [git_cwd]):
            if inside(a, git_cwd, r) or (force_ign and holds(a, git_cwd, r)):
                return f"`git clean` over {a}"
            if holds(a, git_cwd, r) and _has_unignored_custody(a, git_cwd, r):
                return f"`git clean` over unignored {a}"
    elif sub == "add":
        force_add = any(o == "--force" or (o.startswith("-") and not o.startswith("--") and "f" in o[1:]) for o in sub_opts)
        has_all = any(o in ("-A", "--all") or (o.startswith("-") and not o.startswith("--") and "A" in o[1:]) for o in sub_opts)
        raw_targets = sub_args or ([git_cwd] if has_all else [])
        targets = [(a, t) for a in raw_targets for t in (expand(a, git_cwd, r.dirs) if (sub_args and any(c in a for c in "*?[")) else [a])]
        for raw, a in targets:
            if inside(a, git_cwd, r) or (force_add and holds(a, git_cwd, r)):
                return f"`git add` over {raw}"
            if not force_add and holds(a, git_cwd, r) and _has_unignored_custody(a, git_cwd, r):
                return f"`git add` over unignored {raw}"
    elif sub == "diff" and ("--no-index" in sub_opts or _implicit_diff_no_index(git_cwd, sub_args)):
        for a in sub_args:
            if inside(a, git_cwd, r) or holds(a, git_cwd, r):
                return f"`git diff --no-index` on {a}"
    elif sub == "grep" and ("--no-index" in sub_opts or "--untracked" in sub_opts or "--recurse-submodules" in sub_opts):
        has_pat = any(o in ("-e", "-f", "--file", "--and", "--or", "--regexp") or o.startswith(("--regexp=", "--file=")) or bool(re.match(r"^-[A-Za-z0-9]*[ef]", o)) for o in sub_opts)
        for a in ((sub_args if has_pat else sub_args[1:]) or [git_cwd]):
            if inside(a, git_cwd, r) or holds(a, git_cwd, r):
                return f"`git grep` over {a}"
    return None


_FILTER_VAL_OPTS = {
    "head": {"-n", "-c", "--lines", "--bytes"},
    "tail": {"-n", "-c", "--lines", "--bytes"},
    "sort": {"-k", "-t", "-o", "-S", "-T", "--key", "--field-separator", "--output", "--buffer-size",
             "--temporary-directory", "--parallel", "--compress-program", "--random-source", "--batch-size"},
    "uniq": {"-f", "-s", "-w", "--skip-fields", "--skip-chars", "--check-chars", "--group"},
    "cut": {"-b", "-c", "-d", "-f", "--bytes", "--characters", "--delimiter", "--fields", "--output-delimiter"},
    "nl": {"-b", "-d", "-f", "-h", "-i", "-l", "-n", "-s", "-v", "-w"},
    "fold": {"-w", "--width"},
    "fmt": {"-w", "--width", "-p", "--prefix"},
    "sed": {"-e", "--expression", "-f", "--file"},
    "awk": {"-F", "--field-separator", "-v", "--assign", "-f", "--file"},
    "gawk": {"-F", "--field-separator", "-v", "--assign", "-f", "--file"},
    "mawk": {"-F", "--field-separator", "-v", "--assign", "-f", "--file"},
    "nawk": {"-F", "--field-separator", "-v", "--assign", "-f", "--file"},
}
_PASSTHROUGH_SIMPLE = {"cat", "tac", "rev", "strings"}


def _is_stdin_passthrough(verb: str, rest: list, opts: list) -> bool:
    if verb in ("tr", "tee"):
        return True
    if verb in GREPS:
        if set(opts) & GREP_NO_PATTERN:
            return False
        wp = walk_paths(verb, rest)
        has_pat = any(GREP_PATTERN_OPT.match(o) for o in opts)
        files = wp if has_pat else wp[1:]
        return all(f == "-" for f in files)
    if verb in _PASSTHROUGH_SIMPLE:
        _, pos = _filter_pos_args(rest, set())
        return all(a == "-" for a in pos)
    if verb not in _FILTER_VAL_OPTS:
        return False
    fopts, pos = _filter_pos_args(rest, _FILTER_VAL_OPTS[verb])
    if verb == "sed":
        if any(o in ("-i", "--in-place") or o.startswith("--in-place=") or (o.startswith("-") and not o.startswith("--") and "i" in o[1:]) for o in fopts):
            return False
        has_sc = any(o in ("-e", "--expression", "-f", "--file") or o.startswith(("--expression=", "--file=")) or (o.startswith("-") and not o.startswith("--") and ("e" in o[1:] or "f" in o[1:])) for o in fopts)
        return all(a == "-" for a in (pos if has_sc else pos[1:]))
    if verb in ("awk", "gawk", "mawk", "nawk"):
        has_sc = any(o in ("-f", "--file") or o.startswith("--file=") or (o.startswith("-") and not o.startswith("--") and "f" in o[1:]) for o in fopts)
        return all(a == "-" for a in (pos if has_sc else pos[1:]))
    return all(a == "-" for a in pos)


def _pipe_next(verb: str, rest: list, opts: list, args: list, cmd_cwd: str, r: Rules, pipe_words: list, pipe_dirs: list, piped: bool, has_stdin_redir: bool) -> tuple:
    if not r.fence and verb == "find":
        return _pipe_upstream(verb, rest, args, cmd_cwd, r.dirs)
    if not r.fence and piped and not has_stdin_redir and (pipe_words or pipe_dirs):
        if _is_stdin_passthrough(verb, rest, opts):
            return pipe_words, pipe_dirs
    return [], []


def _pipe_upstream(verb: str, rest: list, args: list, cmd_cwd: str, dirs: list) -> tuple:
    """Items an upstream echo, printf, ls or find would send over a pipe to xargs."""
    if verb == "echo":
        out = [w for a in args if not re.match(r"^-[neE]+$", a) for w in (expand(a, cmd_cwd, dirs) if any(c in a for c in "*?[") else a.split())]
        return out, []
    if verb == "printf" and args:
        vals = [a for a in args if a != "--" and not re.match(r"^-v$", a)]
        return _printf_words(vals), []
    if verb == "ls":
        return [], [resolve(a, cmd_cwd) for a in args] or [cmd_cwd]
    if verb == "find":
        return [], [resolve(a, cmd_cwd) for a in (walk_paths("find", rest) or [cmd_cwd])]
    return [], []


def _xargs_hit(verb: str, rest: list, args: list, cmd_cwd: str, r: Rules, pipe_words: list, pipe_dirs: list, repl: str, depth: int = 0) -> str | None:
    """Inspect upstream piped/here-string names fed into xargs."""
    if verb in r.harmless and verb != "git":
        return None
    walks = verb in RECURSIVE or verb in CWD_WALKERS or (verb == "find" and not _exec_harmless(rest, r.harmless))
    sub_code = [a.replace(repl, pw) for a in args if repl in a for pw in pipe_words] if repl and pipe_words else []
    if sub_code and (verb in SHELL or INTERPRETER.match(verb) or verb == "eval"):
        code_verb = "sh" if verb == "eval" else verb
        for code in sub_code:
            hit = code_hit(code_verb, code, cmd_cwd, r, depth)
            if hit:
                return hit
    cands = list(pipe_words) + sub_code
    for item in cands:
        if inside(item, cmd_cwd, r) or (walks and holds(item, cmd_cwd, r)):
            return f"`xargs {verb}` on {item}"
    # a find or ls upstream sends the names under its folders: any of them may be a custody file, and git reads a
    # name it is handed in more subcommands than a list keeps (`commit -F`, `hash-object`; finding 7), so git counts
    for d in pipe_dirs:
        if inside(d, cmd_cwd, r) or holds(d, cmd_cwd, r):
            return f"`xargs {verb}` over {d}"
    return None


def _nonfence_walk_hit(verb: str, rest: list, opts: list, cmd_cwd: str, r: Rules, piped: bool, has_stdin_redir: bool) -> str | None:
    """Judge recursive readers and cwd walkers (grep -r, rg, tar -C, cp -R, find -exec) for non-fence rules."""
    if verb in GREPS:
        for idx, o in enumerate(rest):
            if (o == "--file" or re.match(r"^-[A-Za-z0-9]*f$", o)) and idx + 1 < len(rest) and inside(rest[idx + 1], cmd_cwd, r):
                return f"`{verb} -f` reading {rest[idx + 1]}"
            if o.startswith("--file=") and inside(o.split("=", 1)[1], cmd_cwd, r):
                return f"`{verb}` reading {o.split('=', 1)[1]}"
            if (gf := re.match(r"^-[A-Za-z0-9]*f(.+)$", o)) and inside(gf.group(1), cmd_cwd, r):
                return f"`{verb} -f` reading {gf.group(1)}"
    is_rec_grep = verb in ("grep", "egrep", "fgrep") and any(RECURSE_FLAG.match(o) for o in opts)
    eff_piped = piped and not has_stdin_redir
    is_default_walk = verb in WALKS_BY_DEFAULT and not eff_piped and "-" not in rest and not (NO_WALK & set(opts))
    walks = is_rec_grep or is_default_walk or (verb in RECURSIVE and verb not in GREPS) or (verb == "find" and bool({"-exec", "-execdir", "-ok", "-okdir"} & set(rest)))
    if not (walks or (verb in WALKS_BY_DEFAULT and walk_paths(verb, rest))):
        return None
    if verb == "tar":
        return _tar_hit(rest, cmd_cwd, r)
    words = walk_paths(verb, rest)
    if verb in GREPS and words and not any(GREP_PATTERN_OPT.match(o) for o in opts) and not (GREP_NO_PATTERN & set(opts)):
        words = words[1:]
    if verb == "find" and not words:
        words = ["."]
    for a in words:
        if holds(a, cmd_cwd, r):
            return f"`{verb}` over {a}, which holds the folder"
    if walks and (is_rec_grep or verb in WALKS_BY_DEFAULT):
        found = [m for a in words for m in expand(a, cmd_cwd, r.dirs) if there(resolve(m, cmd_cwd))]
        if not found and holds(cmd_cwd, cmd_cwd, r):
            return f"`{verb}` over {cmd_cwd}, which holds the folder"
    return None


def _heredocs_and_subst_hit(cmd: str, cwd: str, r: Rules, depth: int) -> tuple:
    """Scan heredoc bodies and $(…)/backtick substitutions, returning (stripped cmd, hit)."""
    cmd, bodies = split_heredocs(cmd)
    for line, body, _ in bodies:
        try:
            seg = next((s for s in segments(line) if any(t.startswith("<<") for t in s)), [])
        except ValueError:
            seg = line.split()
        verb = verb_of(seg)
        if INTERPRETER.match(verb) or verb in SHELL or verb == "eval":
            hit = code_hit(verb, body, cwd, r, depth)
            if hit:
                return cmd, hit
    if depth < 3:
        for m in SUBST.finditer(blank_single_quoted(cmd)):
            hit = _parsed_bash_hit(m.group(1) or m.group(2) or "", cwd, r, depth + 1)
            if hit:
                return cmd, hit
    return cmd, None


def _strip_seg_redirects(seg: list, cwd: str, r: Rules) -> tuple:
    """Strip redirections from seg, returning (words, here_strings, has_stdin_redir, hit)."""
    words, skip, here_strings, has_stdin_redir = [], False, [], False
    for i, tok in enumerate(seg):
        if skip:
            skip = False
            continue
        if is_redirect(tok):
            nxt = seg[i + 1] if i + 1 < len(seg) else ""
            skip = True
            if tok == "<<<":
                if nxt:
                    here_strings.append(nxt)
                has_stdin_redir = True
            else:
                if "<" in tok:
                    has_stdin_redir = True
                if nxt and not nxt.isdigit() and not nxt.startswith("&") and inside(nxt, cwd, r):
                    return [], [], has_stdin_redir, f"a redirection {'into' if '>' in tok else 'from'} {nxt}"
            continue
        words.append(tok)
    return words, here_strings, has_stdin_redir, None


def _xargs_expanded_hit(
    xwords: list, xcwd: str, r: Rules, items: list, xrepl: str, has_stdin_redir: bool, depth: int,
) -> tuple[str | None, list, list]:
    """Re-evaluate post-`xargs` tokens with `-I` substitutions or appended pipe/here-string items, returning
    (hit, the words and folders those commands would send down a pipe): `echo <file> | xargs echo | xargs cat`
    and `… | xargs -I% find % | xargs cat` hand the expanded names on (finding 8)."""
    if not xwords or not items or depth >= 3:
        return None, [], []
    cands = (
        [[w.replace(xrepl, it) if xrepl in w else w for w in xwords] for it in items[:200]]
        if xrepl
        else [xwords + items]
    )
    out_words, out_dirs = [], []
    for sub_words in cands:
        hit, npw, npd, _ = _eval_seg(sub_words, xcwd, [], r, [], [], [], False, has_stdin_redir, depth + 1)
        if hit:
            return hit, [], []
        out_words += npw[:2000 - len(out_words)]
        out_dirs += npd[:2000 - len(out_dirs)]
    return None, out_words, out_dirs


def _eval_seg(
    words: list, cwd: str, dir_stack: list, r: Rules,
    pipe_words: list, pipe_dirs: list, here_strings: list,
    piped: bool, has_stdin_redir: bool, depth: int,
) -> tuple[str | None, list, list, str]:
    """Evaluate one redirect-stripped simple command segment, returning (hit, pipe_words, pipe_dirs, cwd)."""
    # a cd behind env, xargs, sudo or timeout runs in a child and leaves the shell where it was
    lead = next((w for w in words if not (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w) or (r.fence and w in KEYWORDS))), "")
    in_shell = os.path.basename(lead) in ("cd", "pushd", "popd", "command")
    words, cmd_cwd, via_xargs, xfiles, xrepl, xwords, xcwd, uhit = _unwrap_cmd(words, cwd, r)
    if uhit:
        return uhit, [], [], cwd
    items, xpw, xpd = [], [], []
    if via_xargs:
        for af, acwd in xfiles:
            if inside(af, acwd, r):
                return f"`xargs -a` reading {af}", [], [], cwd
        items = pipe_words + [tok for hs in here_strings for tok in hs.split()]
        xhit, xpw, xpd = _xargs_expanded_hit(xwords, xcwd, r, items, xrepl, has_stdin_redir, depth)
        if xhit:
            return xhit, [], [], cwd
    hit, npw, npd, new_cwd = _eval_verb(words, cwd, cmd_cwd, dir_stack if in_shell else [], r, pipe_words, pipe_dirs, items, here_strings,
                                        piped, has_stdin_redir, depth, via_xargs, xrepl)
    if not in_shell:
        new_cwd = cwd
    return (hit, [], [], new_cwd) if hit else (None, npw + xpw, npd + xpd, new_cwd)


def _eval_verb(
    words: list, cwd: str, cmd_cwd: str, dir_stack: list, r: Rules,
    pipe_words: list, pipe_dirs: list, items: list, here_strings: list,
    piped: bool, has_stdin_redir: bool, depth: int, via_xargs: bool, xrepl: str,
) -> tuple[str | None, list, list, str]:
    """_eval_seg's verb, once its wrappers are unwrapped: (hit, pipe_words, pipe_dirs, cwd)."""
    if not words:
        return None, [], [], cwd
    verb, rest = os.path.basename(words[0]), words[1:]
    if (((verb == "git" and not _reads_only(words))
            or (verb != "git" and verb not in JOIN_NEVER and verb not in r.harmless and verb not in ("eval", "watch")))
            and depth < 3 and any(w in SHELL_OPS or w in QUOTED_PARENS or isinstance(w, _Quoted) for w in rest)):
        hit = code_hit("sh", " ".join(words), cmd_cwd, r, depth)
        if hit:
            return hit, [], [], cwd
    opts, args = [w for w in rest if w.startswith("-")], [w for w in rest if not w.startswith("-")]
    stepped, new_cwd = _step_dir_cmd(verb, args, cmd_cwd, dir_stack, r)
    if stepped:
        return None, [], [], new_cwd
    if (verb == "secrets" or any(w.endswith("bin/secrets") for w in words)) and "--fix" in words:
        return "`secrets check --fix` — link with `ln -s`; empty placeholders arrive at the next session start", [], [], cwd
    if via_xargs:
        xhit2 = _xargs_hit(verb, rest, args, cmd_cwd, r, items, pipe_dirs, xrepl, depth)
        if xhit2:
            return xhit2, [], [], cwd
    if r.fence:
        hit, args = fence_hit(verb, rest, args, cmd_cwd, r, piped and not via_xargs and not has_stdin_redir)
        if hit is not None:
            if hit:
                return hit, [], [], cwd
            npw, npd = _pipe_upstream(verb, rest, args, cmd_cwd, r.dirs)
            return None, npw, npd, cwd
    if r.custody_git and verb == "git":
        ghit = _git_nonfence_hit(rest, cmd_cwd, r)
        if ghit:
            return ghit, [], [], cwd
        return None, [], [], cwd
    if verb in r.harmless and not (verb == "find" and not _exec_harmless(rest, r.harmless)):
        npw, npd = _pipe_upstream(verb, rest, args, cmd_cwd, r.dirs)
        return None, npw, npd, cwd
    if verb == "ln" and any(re.match(r"^-[A-Za-z]*s|^--symbolic$", o) for o in opts):
        return None, pipe_words, pipe_dirs, cwd
    follow = verb not in LINK_ITSELF
    eq = [w for w in rest if "=" in w and not (r.fence and verb in GREPS and not (w.startswith("-") and not w.startswith("--regexp=")))]
    for v in [words[0]] + args + [w.split("=", 1)[1] for w in eq]:
        if inside(v, cmd_cwd, r, follow):
            return f"`{verb}` on {v}", [], [], cwd
    if verb == "watch" and rest:
        hit = code_hit("sh", " ".join(rest), cmd_cwd, r, depth)
        if hit:
            return hit, [], [], cwd
    if INTERPRETER.match(verb) or verb in SHELL or verb == "eval":
        code = [rest[j + 1] for j, o in enumerate(rest[:-1]) if re.match(r"^-[A-Za-z]*[ce]$", o)]
        if here_strings and (verb in SHELL or verb == "eval" or (INTERPRETER.match(verb) and _interp_args(rest)[1])):
            code += here_strings
        for c in (code if verb != "eval" else rest + [" ".join(rest)] + here_strings):
            hit = code_hit("sh" if verb == "eval" else verb, c, cmd_cwd, r, depth)
            if hit:
                return hit, [], [], cwd
    if not r.fence:
        whit = _nonfence_walk_hit(verb, rest, opts, cmd_cwd, r, piped and not via_xargs, has_stdin_redir)
        if whit:
            return whit, [], [], cwd
    npw, npd = _pipe_next(verb, rest, opts, args, cmd_cwd, r, pipe_words, pipe_dirs, piped, has_stdin_redir)
    return None, npw, npd, cwd


def _parsed_bash_hit(cmd: str, cwd: str, r: Rules, depth: int = 0) -> str | None:
    """The parser's reading of a command (bash_hit runs it beside main's)."""
    cmd, hit = _heredocs_and_subst_hit(cmd, cwd, r, depth)
    if hit:
        return hit
    try:
        segs = list(segments_with_seps(cmd))
    except ValueError:
        for c in r.candidate.findall(cmd):
            if ("/" in c or c == ".env") and inside(c, cwd, r):
                return f"{c}, in a command this guard could not parse"
        return None
    dir_stack, pipe_words, pipe_dirs = [], [], []
    for seg, sep in segs:
        piped = sep in ("|", "|&")
        if not piped:
            pipe_words, pipe_dirs = [], []
        words, here_strings, has_stdin_redir, rhit = _strip_seg_redirects(seg, cwd, r)
        if rhit:
            return rhit
        if r.fence and words and words[0] == "for":
            continue
        hit, pipe_words, pipe_dirs, cwd = _eval_seg(
            words, cwd, dir_stack, r, pipe_words, pipe_dirs, here_strings, piped, has_stdin_redir, depth,
        )
        if hit:
            return hit
    return None


def bash_hit(cmd: str, cwd: str, r: Rules, depth: int = 0) -> str | None:
    """What the command would read or write in the rules' folders, or None.

    Two readers, either one's denial stands. The parser (_parsed_bash_hit) follows wrappers, pipes and
    xargs to the command that runs and the folder it runs in; main's reader (_main_bash_hit, origin/main's
    at comms S5's fork) treats every word after a wrapper as a path in the segment's cwd. Alone, the parser
    passed 4,614 of the 46,537 commands main denied in a differential run over 95,625 generated commands
    (`xargs -a <file> env -C /tmp cat`, `sudo -u x ls <file>`; 3,564 after the narrow round's fixes, comms S5).
    AGENTS.md's trap says a guard narrowed against a false positive keeps every denial main had, and this one
    narrows nothing on purpose (its one allow is Claude's own Grep, in touches), so main's reader is its floor:
    with it the same run loses none. Deleting it needs that differential run again."""
    forms = dict.fromkeys((cmd, CONFIG_DIR_DEFAULT.sub(lambda m: "$CLAUDE_CONFIG_DIR" if os.environ.get("CLAUDE_CONFIG_DIR") else m[1], cmd)))   # as typed, then as the variable (its value may hold a space) or the default
    return next((hit for c in forms if (hit := _parsed_bash_hit(c, cwd, r, depth) or _main_bash_hit(c, cwd, r, depth))), None)


def _main_code_hit(verb, code, cwd, r, depth):
    """code_hit for main's reader: shell code goes back to it."""
    if verb in SHELL:
        return _main_bash_hit(code, cwd, r, depth + 1) if depth < 3 else None
    return code_hit(verb, code, cwd, r, depth)


def _main_bash_hit(cmd, cwd, r, depth=0):
    """origin/main's bash_hit as comms S4 left it, word for word but for its own recursion: the floor under the
    parser above (see bash_hit)."""
    cmd, bodies = split_heredocs(cmd)
    for line, body, _ in bodies:   # a body is data unless an interpreter or a shell reads it
        try:
            seg = next((s for s in segments(line) if any(t.startswith("<<") for t in s)), [])
        except ValueError:
            seg = line.split()
        verb = verb_of(seg)
        if INTERPRETER.match(verb) or verb in SHELL or verb == "eval":
            hit = _main_code_hit(verb, body, cwd, r, depth)
            if hit:
                return hit
    if depth < 3:   # $(…) and backticks run even inside double quotes; not inside single ones
        for m in SUBST.finditer(blank_single_quoted(cmd)):
            hit = _main_bash_hit(m.group(1) or m.group(2) or "", cwd, r, depth + 1)
            if hit:
                return hit
    try:
        segs = list(segments_with_seps(cmd))
    except ValueError:   # unbalanced quotes: judge path-like mentions in the raw text
        for c in r.candidate.findall(cmd):
            if ("/" in c or c == ".env") and inside(c, cwd, r):
                return f"{c}, in a command this guard could not parse"
        return None
    for seg, sep in segs:
        words, skip = [], False
        for i, tok in enumerate(seg):
            if skip:
                skip = False
                continue
            if is_redirect(tok):
                nxt = seg[i + 1] if i + 1 < len(seg) else ""
                skip = True
                if nxt and not nxt.isdigit() and not nxt.startswith("&") and inside(nxt, cwd, r):
                    return f"a redirection {'into' if '>' in tok else 'from'} {nxt}"
                continue
            words.append(tok)
        if r.fence and words and words[0] == "for":   # `for r in <projects>/*/`: names, as echo prints them
            continue
        while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]) or words[0] in WRAPPERS
                         or (r.fence and words[0] in KEYWORDS)):
            m = re.match(r"^(GIT_DIR|GIT_WORK_TREE|GIT_COMMON_DIR)=(.*)$", words[0])
            if r.fence and m and inside(m.group(2), cwd, r):
                return f"`git` in {m.group(2)}"
            words.pop(0)
        if not words:
            continue
        verb, rest = os.path.basename(words[0]), words[1:]
        # a word that is exactly a shell operator was quoted or escaped (`\;`, `';'`): _prep_shell keeps it in its
        # word, yet eval, ssh, parallel and the like join their words and parse the line again, where it splits; judge
        # the joined line too, as main's tokenizer split it (find's `-exec … \;` keeps its own reading; the finish
        # review's round 2, 2026-11-07)
        # never for a verb that hands its words to no shell: a harmless reader (`grep ';' f`), or the grouping `\(` of
        # find and test (the finish review's round 3: readers were refused, quoted parens lost main's denials). git is
        # joined though harmless unless it only reads (`_reads_only`: a built-in subcommand, no `-c` that runs): a `!`
        # alias hands its words to sh (`git -c 'alias.x=!f() { eval "$@"; }; f' x … ';' …`, which main denied), while
        # `git commit -m ';' -m <words>` is text. A quoted redirect (`'>'`, `\<`) joins too, as main read one as a
        # redirect (the fourth landing's review). Not eval or watch: each joins its own words below, without
        # its name, so a `cd` among them carries to what follows (`eval cd X \; cat rel`); judging both is twice the
        # cost in a budget every guard shares
        if (((verb == "git" and not _reads_only(words))
                or (verb != "git" and verb not in JOIN_NEVER and verb not in r.harmless and verb not in ("eval", "watch")))
                and depth < 3 and any(w in SHELL_OPS or w in QUOTED_PARENS or isinstance(w, _Quoted) for w in rest)):
            hit = _main_code_hit("sh", " ".join(words), cwd, r, depth)
            if hit:
                return hit
        opts = [w for w in rest if w.startswith("-")]
        args = [w for w in rest if not w.startswith("-")]
        if verb == "cd" or (r.fence and verb == "pushd"):   # the fence takes a glob's first match, as the shell does
            cwd = resolve(_entered(args[0], cwd, r.dirs) if r.fence else args[0], cwd) if args else expanduser("~")
            continue
        if (verb == "secrets" or any(w.endswith("bin/secrets") for w in words)) and "--fix" in words:
            return ("`secrets check --fix` — link with `ln -s`; empty placeholders arrive at the "
                    "next session start")
        if r.fence:
            hit, args = fence_hit(verb, rest, args, cwd, r, sep in ("|", "|&"))
            if hit is not None:
                if hit:
                    return hit
                continue
        if verb in r.harmless and not (verb == "find" and not _exec_harmless(rest, r.harmless)):
            continue
        if verb == "ln" and any(re.match(r"^-[A-Za-z]*s|^--symbolic$", o) for o in opts):
            continue
        follow = verb not in LINK_ITSELF
        # a fence grep's pattern is text, `--regexp=<path>` and `'X=<path>'` too
        eq = [w for w in rest if "=" in w and not (r.fence and verb in GREPS and not (w.startswith("-") and not w.startswith("--regexp=")))]
        values = [words[0]] + args + [w.split("=", 1)[1] for w in eq]
        for v in values:
            if inside(v, cwd, r, follow):
                return f"`{verb}` on {v}"
        # eval and watch join their words with spaces and parse the line again, so an escaped `\;` that stays inside
        # its word here splits there: judge the joined line too, as main's tokenizer split it (the finish review, 2026-11-07)
        if verb == "watch" and rest:
            hit = _main_code_hit("sh", " ".join(rest), cwd, r, depth)
            if hit:
                return hit
        if INTERPRETER.match(verb) or verb in SHELL or verb == "eval":
            code = [rest[j + 1] for j, o in enumerate(rest[:-1]) if re.match(r"^-[A-Za-z]*[ce]$", o)]
            for c in (code if verb != "eval" else rest + [" ".join(rest)]):
                hit = _main_code_hit("sh" if verb == "eval" else verb, c, cwd, r, depth)
                if hit:
                    return hit
        if not r.fence and (verb in RECURSIVE or (verb == "find" and {"-exec", "-execdir", "-ok", "-okdir"} & set(rest))):   # the fence: fence_hit
            # a grep walks only with -r, and never its pattern: `ls -p ~ | grep -v /` holds nothing; GNU find with no path walks `.`
            walked = ([] if not any(RECURSE_FLAG.match(o) for o in opts) and verb in ("grep", "egrep", "fgrep")
                      else args[1:] if verb in GREPS and not any(GREP_PATTERN_OPT.match(o) for o in opts)
                      else (args + ["."] if verb == "find" and not walk_paths("find", rest) else args))
            for a in walked:
                if holds(a, cwd, r):
                    return f"`{verb}` over {a}, which holds the folder"
    return None


def _tool(word):
    """`sessionpipe`, `/opt/homebrew/bin/sessionpipe`, `sessionpipe@latest`, `…/sessionpipe/dist/cli.js`
    → "sessionpipe"; the same for the front end; anything else ''."""
    w = word.rsplit("=", 1)[-1].strip("`'\"(){}!;$")   # `alias.x=!sessionpipe`, `--run=sessionpipe`
    if not w or w.startswith("@"):
        return ""
    for tool in filter(None, (DAEMON, FRONT)):
        if os.path.basename(w.split("@")[0]) == tool or re.search(r"(^|/)%s/(dist|bin|lib)/" % re.escape(tool), w):
            return tool
    return ""


def _command_word(words):
    """The simple command's own command word and the words after it: keywords, assignments and
    wrappers in front stripped."""
    while words and (words[0] in KEYWORDS or words[0] in WRAPPERS
                     or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0])):
        words = words[1:]
    return (os.path.basename(words[0]), words[1:]) if words else ("", [])


def _is_script(word):
    """A command word that names a script by its path (`bin/memo`, `<home>/…/hooks/bulletin.py`), not a
    system tool or one that runs its arguments as a command."""
    base = os.path.basename(word)
    return ("/" in word and not _tool(word) and not expanduser(word).startswith(SYSTEM_DIRS)
            and base not in SHELL and base not in RUNNERS and not INTERPRETER.match(base))


def _searched(words):
    """(the words of a simple command that can run something, whether it runs a script file): a
    script's own argv is data (review S3, 2026-10-16) — `python3 hooks/bulletin.py --post "…"`,
    `bin/knowledge-commit -m "…"`. A script that is sessionpipe's own (`node …/sessionpipe/dist/cli.js
    install`) is searched whole."""
    words = _strip_redirects(words)
    verb, rest = _command_word(words)
    n = len(words) - len(rest)   # the words up to and including the command word
    if INTERPRETER.match(verb):
        script, _ = _interp_args(rest)
        if script is None or _tool(rest[script]):
            return words, False
        return words[:n + script], True
    if n and _is_script(words[n - 1]):
        return words[:n], True
    return words, False


def _reads_stdin_code(words):
    """The simple command runs what arrives on stdin: a shell anywhere in it (`xargs sh`, `ssh host
    bash`), or an interpreter reading its code from stdin (`python3`, `python3 -`)."""
    if any(os.path.basename(w) in SHELL for w in words):
        return True
    verb, rest = _command_word(_strip_redirects(words))
    return bool(INTERPRETER.match(verb)) and _interp_args(rest)[1]


def _reads_only(words):
    verb, rest = _command_word(words)
    if verb in READERS:
        return True
    if verb == "sed":
        return not _sed_execs(rest)
    if verb == "git":   # past -C <dir>, -c <key=value>, --git-dir / --work-tree to the subcommand
        i = 0
        while i < len(rest):
            w = rest[i]
            if w in GIT_VALUE_OPTS:
                if w == "-c" and GIT_RUNS.search(rest[i + 1].lower() if i + 1 < len(rest) else ""):
                    return False
                i += 2
            elif w.startswith("-"):
                i += 1
            else:
                break
        sub = rest[i] if i < len(rest) else ""
        return sub in GIT_READS and not any(w.startswith("!") for w in rest)
    if verb == "gh":   # gh pr create --body "…" carries text; alias, extension and ssh run code
        subs = [w for w in rest if not w.startswith("-")][:2]
        return not (GH_RUNS & set(subs))
    return False


def _verb_after(words):
    """The deny verb a sessionpipe / front-end word is followed by in `words`, or None."""
    clean = [w.strip("`'\"(){};") for w in words]
    for i, w in enumerate(clean):
        tool = _tool(words[i])
        if not tool:
            continue
        if tool == FRONT and ({"-h", "--help"} & set(clean)):
            continue  # the front end's parser honours -h anywhere; sessionpipe has no help flag
        verbs = SESSIONPIPE_VERBS if tool == DAEMON else FRONT_VERBS
        for j in range(i + 1, len(clean)):
            one, two = (clean[j],), (clean[j], clean[j + 1] if j + 1 < len(clean) else "")
            if one in verbs:   # `update off` too: 0.5.0's update() ignores its arguments
                return "%s %s" % (tool, clean[j])
            if two in verbs:
                return "%s %s" % (tool, " ".join(two))
    return None


def _raw(text):
    m = RAW_SP.search(text) or (RAW_SS.search(text) if RAW_SS else None)
    return re.sub(r"\s+", " ", m.group(0))[:80] if m else None


def _substitutions(text, depth):
    """The first hit in the `$(…)` and backtick bodies of `text` (already blanked as needed)."""
    for m in SUBST.finditer(text):
        hit = sessionpipe_hit(m.group(1) or m.group(2) or "", depth + 1)
        if hit:
            return hit
    return None


def sessionpipe_hit(cmd, depth=0):
    """The sessionpipe / front-end command anywhere in `cmd` that ungates its hooks or ships past
    the gate, or None (module docstring: searched, not parsed; fail-closed)."""
    # Every hit below needs one of the two names in the text; quotes and backslashes a shell would
    # drop are dropped first (`sess'ion'pipe`). Most Bash calls end here, the hook runs on all of
    # them; at depth it prunes the `$(…)`, quoted words and bodies that name neither.
    if not GATED_RE.search(re.sub(r"[\\'\"]", "", cmd)):
        return None
    if depth > 4:
        return _raw(cmd)
    main, bodies = split_heredocs(cmd)
    try:
        segs = list(segments_with_seps(main))
    except ValueError:   # unbalanced quotes: the raw text decides
        return _raw(cmd)
    # anything piped into a shell or into code read from stdin: no simple command only reads, and
    # every quoted word is raw text too (`echo "…os.system('…')" | python3`, review S2c)
    piped = any(sep in ("|", "|&") and _reads_stdin_code(seg) for seg, sep in segs)
    hit = _substitutions(blank_single_quoted(main), depth)   # $(…) and backticks run, inside "…" too
    if hit:
        return hit
    for line, body, quoted in bodies:
        if not quoted:   # `<<EOF`: bash runs the body's $(…) and backticks before any reader sees it
            hit = _substitutions(re.sub(r"\\[`$\\]", "_", body), depth)
            if hit:
                return hit
        try:
            opener = next((s for s in segments(line) if any(t.startswith("<<") for t in s)), [])
        except ValueError:   # split on whitespace: drop an attached `<<'EOF'` or `>file` itself
            opener = [w for w in line.split() if not re.match(r"^[0-9&]*[<>]", w)]
        if not piped and (_reads_only(opener) or _searched(opener)[1]):
            continue   # `cat > notes.md <<'EOF'`, `git commit -F - <<'EOF'`, `python3 bin/x.py <<'EOF'`: data
        verb, _ = _command_word(opener)
        if INTERPRETER.match(verb):
            hit = _raw(body)
        else:
            hit = (_raw(body) if piped else None) or sessionpipe_hit(body, depth + 1)
        if hit:
            return hit
    for seg, _ in segs:
        if _reads_only(seg) and not piped:
            continue
        words = _strip_redirects(seg) if piped else _searched(seg)[0]
        hit = _verb_after(words)
        if hit:
            return hit
        # code, or sed's s///e replacement text (sed reaches here only when it runs a command)
        raw = piped or bool(INTERPRETER.match(_command_word(words)[0])) or _command_word(words)[0] == "sed"
        for w in words:   # a quoted word is a command of its own: ssh host '…', bash -c "…", eval "…"
            if re.search(r"[\s;&|()`$<>]", w):
                # printf / echo text fed to sh: its \n and \t separate words (review S2d)
                hit = (_raw(w) if raw else None) or sessionpipe_hit(re.sub(r"\\[nt]", "\n", w), depth + 1)
                if hit:
                    return hit
    return None


def sheep():
    """keel's `sheep`, by the path a session can run: the regatta checkout's module, else the bare
    name (the overlay's copy was the second choice until B14b, 2026-10-23, which deleted it)."""
    return module_tool("keel", "sheep")


def module_tool(module, name):
    """A regatta module's bin tool by the path a session can run (the `home` file's checkout), else its bare name."""
    base = config_lines("home")
    if not TEXT_ONLY and base and os.path.isfile(os.path.join(expanduser(base[0]), "modules", module, "bin", name)):
        return os.path.join(expanduser(base[0]), "modules", module, "bin", name)
    return name


# ---- the fence (knowledge-layers S2, 2026-10-21) ------------------------------------------------
# A scope flagged `"confidential": true` in the registry is a node nothing outside it reads: a
# session that started outside the scope is refused the scope's paths, a session that started inside
# it is not (wherever it has cd'd since: below), and every open scope stays open. The paths are the
# core's scope_paths(), mirrored below in the stdlib because the guard imports no core (tests/hooks.sh proves the two agree on a fixture; a
# change to one is a change to both). Like the rest of this file it stops accidents, not intent.
#
# Inside means the session STARTED in one of the scope's paths (the node road's D1, the owner's answer of
# 2026-11-03), read from where the session started it, never from a variable a command line can set:
# - the rule from before: the cwd inside, and $CLAUDE_PROJECT_DIR too when set. For a Claude Code call
#   Claude Code sets that variable itself, over any inherited one; a vendor CLI's call (vendor_hook's
#   Codex and Antigravity payloads) may inherit it, so there it can only narrow, never widen.
# - or, for a Claude Code call (one with a `transcript_path`, which Claude Code writes and a vendor
#   payload lacks), its start alone: $CLAUDE_PROJECT_DIR inside, which Claude Code sets for each hook
#   from the session's start folder and neither a Bash `cd` nor EnterWorktree moves, AND the transcript
#   in one of the scope's own session folders (a login's `projects/<slug>/`, named for that start), so
#   both of Claude Code's records agree. A session started at a scope's checkout or worktree (not a
#   subfolder of one, whose session folder no scope path names) that `cd`s out keeps its scope (the
#   Bash tool carries a cd into the next call's cwd, and judging by that cwd alone locked a confidential
#   repo's own session out of it for the rest of its life, 2026-11-18); one started outside stays fenced
#   whatever it `cd`s into or enters, and so does an open folder whose slug equals a scope's
#   (`node_knowledge`). Only a login's session folders count, and not when CLAUDE_CODE_PROJECT_DIR_NAME
#   is set, which lets a command line name the session folder. EnterWorktree into a scope's repo from
#   outside is refused like a read of it besides (fence_what): it would branch the confidential repo.
# - a vendor call (vendor_hook's payload, `regatta_cli` and `regatta_start`) is judged by its CLI's own
#   record of where the session started, in place of the cwd: the cwd Codex runs the hook in (its event `cwd`
#   is the call's workdir since codex-cli 0.166); each of Antigravity's
#   local workspace paths (a multi-root workspace is inside a scope when any root is, as keel's sheep_gate
#   reads them), or the worktree an unattended run was given. Their model names a `workdir` (`Cwd`) per
#   call, which is where that one command runs, not where the session started: one started in a scope keeps
#   it whatever workdir a call names; one started outside is judged outside, so a command whose workdir lies
#   in a scope meets the Bash rule for a cwd there (fence_hit: only printing and testing pass). No start
#   (agy with no local workspace path) is inside nothing: the call's workdir never stands in for it. An
#   inherited $CLAUDE_PROJECT_DIR still narrows it, as in the first rule. Left as before: text typed into a
#   running Codex shell (write_stdin) is judged at the start, so a `cd` that shell already ran is not seen.
#   Left to intent, as the rule from before always did: `claude --project-config-root <scope>`, a
#   launch flag that names the project dir, and a directory move the user makes in Claude Code itself.
# Refusals inside the budget append time, scope, tool, cwd, session and kind to fence.log, never the requested path.
# Fallback skips logging: that filesystem may be stalled too. The weekly dream reads the log (G3).

def _registry():
    """(repos, scopes), as the core's scope_registry(): ({}, {}) when the registry cannot be read."""
    p = os.environ.get("CLAUDE_REPOS_JSON") or os.path.join(CONFIG, "wharf", "repos.json")
    try:
        d = json.loads(policy_text(p))
        repos, scopes = d.get("repos") or {}, d.get("scopes") or {}
        return (repos, scopes) if isinstance(repos, dict) and isinstance(scopes, dict) else ({}, {})
    except (OSError, ValueError, AttributeError):
        return {}, {}


def _path_key(name, default):
    v = (config_lines("regatta/" + name) or [""])[0]
    return Path(expanduser(v)) if v and os.path.isabs(expanduser(v)) else default


def _members(scope, repos):
    out = []
    listed = (scope or {}).get("repos")
    for m in listed if isinstance(listed, list) else []:   # the core's scope_members: a list only
        if not isinstance(m, str):
            continue
        hits = sorted(k for k in repos if fnmatch.fnmatchcase(k, m)) if any(c in m for c in "*?[") else [m]
        out += [k for k in hits if k not in out]
    return out


def _login_dirs(home):
    """The core's login_dirs(): the home folder's .claude and each accounts.json row's config dir
    that exists, the Orca logins read back included, in the core's order (account_rows, account_home)."""
    def load(p):
        try:
            return json.loads(policy_text(p))
        except Exception:
            return None
    orca = os.environ.get("ACCOUNT_ORCA_FILE") or str(home / ".claude" / "account-orca.json")
    try:
        f = os.environ.get("ACCOUNTS_FILE") or os.path.join(CONFIG, "lighthouse", "accounts.json")
        rows = json.loads(policy_text(f)).get("accounts") or []
    except (OSError, ValueError, AttributeError):
        rows = []
    rows = [dict(a) for a in rows or [] if isinstance(a, dict)]
    synced = load(orca)
    synced = synced if isinstance(synced, dict) else {}
    named = {a.get("label") for a in rows}
    extra = [{"label": label, "via": "orca", "provider": e.get("provider") if isinstance(e.get("provider"), str) else "claude"}
             for label, e in synced.items() if not label.startswith("_") and label not in named and isinstance(e, dict)]
    at = next((n for n, a in enumerate(rows) if a.get("primary")), len(rows))
    out = [home / ".claude"]
    for a in rows[:at] + extra + rows[at:]:
        if a.get("provider", "claude") != "claude":
            continue
        try:
            got = ((load(orca) or {}).get(a.get("label")) or {}).get("home") if a.get("via") == "orca" else a.get("home")
            d = (home / got[2:] if got.startswith("~/") else Path(got)).absolute() if isinstance(got, str) and got else None
        except Exception:
            d = None
        if d and d not in out:
            out.append(d)
    return [d for d in out if (f := look_form(str(d))) is None or os.path.isdir(f)]


@functools.lru_cache(maxsize=None)   # scope_paths() and _scratch() both ask, once per hook call
@_snapshot(lambda: (POLICY, VERDICT_W, TEXT_ONLY), paths=True)
def _trees(top):
    """[Path] — a checkout and every `git worktree list` entry, one per real folder, the first form kept; from git's
    own records (secrets_policy's worktrees), so no slow git spends the budget and opens the fence of one elsewhere."""
    trees = [top]
    look = look_form(str(top))
    if look is None:   # no look under the NAS root, nor past the budget
        return tuple(trees)
    trees += map(Path, _worktrees(Path(look)))
    by_real = {}   # each tree resolved once: a repo can hold hundreds, and every tool call asks
    for t in trees:
        by_real.setdefault(real(t), t)
    return tuple(by_real.values())


@_snapshot(lambda: (POLICY, VERDICT_W, TEXT_ONLY))
def scope_paths(name, home=None):
    """Scope checkouts, worktrees and their session folders; [] for an unknown scope (S2's D1-A)."""
    repos, scopes = _registry()
    if name not in scopes:
        return []
    home = home or Path.home()
    projects = _path_key("projects", Path.home() / "projects")
    logins = _login_dirs(home)
    out, seen = [], set()

    def add(p):
        r = real(p)
        if r not in seen:
            seen.add(r)
            out.append(str(p))
    for key in _members(scopes[name], repos):
        if key not in repos:
            continue
        trees = _trees(projects / key)
        for t in trees:
            add(t)
        add(projects / "transcripts" / key.rsplit("/", 1)[-1])
        for d in logins:
            for t in trees:
                add(d / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(t)))
    return out


@_snapshot(lambda: (POLICY, VERDICT_W, TEXT_ONLY), union=True)
def _forms(paths):
    """Resolved path, parent plus basename (link removal), and linked memory root, retained for fallback."""
    out = []
    for p in paths:
        m = os.path.join(p, "memory")
        forms = [real(p), os.path.join(real(os.path.dirname(p)), os.path.basename(p))]
        if TEXT_ONLY or (look_form(m) == m and not os.path.islink(m)) or real(m) == os.path.join(forms[0], "memory"):   # no link
            m = None
        for f in forms + ([real(m)] if m else []):
            if f not in out:
                out.append(f)
    return out


def _within(p, dirs, proof=False):
    """`p` lies in one of `dirs`. As `proof` (a test that lifts a wall: where a session started, a vendor's
    workspace) a path the walk took to or through the NAS root counts only where it ends there, typed in the root's one
    spelling, the key's own: a link there is never followed, so any other text may hide one that leads out, which a
    lookup used to find."""
    r = real(p)
    if proof and passed(p) and not (
            r == (os.fspath(p).rstrip(os.sep) or os.sep) and any(r == k or r.startswith(k + os.sep) for k in NAS.roots())):
        return False
    return any(r == d or r.startswith(d + os.sep) for d in dirs)


# Path-ish words in code (python -c, a heredoc fed to node): anything holding a slash.
FENCE_CANDIDATE = re.compile(r"[^\s'\"()\[\]{},;=<>|&`]*/[^\s'\"()\[\]{},;=<>|&`]*")
# Only printing and testing: ls and stat are out, as a confidential folder's file names are its own.
FENCE_HARMLESS = {"echo", "printf", "test", "[", "realpath", "readlink"}
FENCE_REASON = ("⛔ {what}: that is `{scope}`'s, a confidential scope (the registry's `confidential: true`), "
                "and nothing outside it reads its checkouts, worktrees, transcripts, memory or scratch folders ({owner}, "
                "knowledge-layers D3, 2026-10-20). This session started outside it. The way out: do that "
                "work in a session started inside the scope, in its knowledge repo {anchor} or a worktree "
                "of it; what it learns reaches the rest through its own weekly pass, as generalised lines. "
                "If the scope should be open, {owner} runs `{scopes} set {scope} --open`. The refusal is "
                "logged; don't retry in another shape.")


def fences(cwd, transcript=None, vendor=None):
    """[(scope, Rules)] for each confidential scope this session is outside of: inside by the cwd and
    $CLAUDE_PROJECT_DIR, or by `transcript` (the payload's transcript_path) in a scope's session folder (above);
    for a vendor call (`vendor`, its session's starts, a list), by one of those starts in place of the cwd, and
    by nothing when the list is empty (above)."""
    scopes = _registry()[1]
    flagged = [n for n, s in scopes.items() if isinstance(s, dict) and s.get("confidential") is True]
    starts = [cwd] + ([os.environ["CLAUDE_PROJECT_DIR"]] if os.environ.get("CLAUDE_PROJECT_DIR") else [])
    if os.environ.get("CLAUDE_CODE_PROJECT_DIR_NAME"):
        transcript = None   # a command line named the session folder: it proves no start
    logins = set(_forms([str(Path(l) / "projects") for l in _login_dirs(Path.home())])) if transcript else set()
    repos, out = _registry()[0], []
    fences.inner, fences.within = [], []
    for name in flagged:
        dirs = _forms(scope_paths(name) + _gone_trees(name, repos, scopes))
        # the scratch folders wall the scope but never make a session its own: home is judged on the
        # scope's paths alone, so a cwd in its scratch folder with no project dir is outside (guard-scratch)
        walled = dirs + [d for d in _forms(_scratch(name, repos, scopes)) if d not in dirs]
        sessions = [d for d in dirs if os.path.dirname(d) in logins]   # a login's projects/<slug>, nothing else
        if vendor is not None:
            home = any(_within(([s] + starts[1:])[-1], dirs, True) and all(_within(x, walled, True) for x in [s] + starts[1:])
                       for s in vendor)
        else:
            home = (_within(starts[-1], dirs, True) and all(_within(x, walled, True) for x in starts)) or \
                bool(transcript and len(starts) > 1 and _within(starts[1], dirs, True) and _within(transcript, sessions, True))
        if not dirs or home:
            fences.inner += walled
            if home:   # never for a scope with no path, which every session on the host would be inside
                fences.within.append((name, dirs))
            continue
        keys = [k.rsplit("/", 1)[-1] for k in _members(scopes[name], repos)]
        # a path behind a shell variable the hook never sees: `$P/<repo>/…`
        literal = re.compile(r"\$\{?\w+\}?/(?:%s)(?:/|$)" % "|".join(map(re.escape, keys))) if keys else None
        out.append((name, Rules(walled, literal, FENCE_CANDIDATE, FENCE_HARMLESS, fence=True)))
    return out


fences.inner = []   # the dirs of the scopes this session is inside: its cwd there is never logged
fences.within = []   # those scopes, each (name, its own folders): the out kind's (secrets_out.py)


@_snapshot(lambda: (POLICY, VERDICT_W, TEXT_ONLY))
def _gone_trees(name, repos, scopes):
    """Each login's session folders of a scope's worktrees that are gone (`<slug>--claude-worktrees-<topic>`):
    scope_paths() names only the trees alive now, and a merged worktree's logs outlive it (the core's
    scope_paths() docstring leaves that prefix to the reader; review S2, 2026-10-22)."""
    projects, out = _path_key("projects", Path.home() / "projects"), []
    for key in _members(scopes.get(name), repos):
        if key in repos:
            for top in dict.fromkeys((str(projects / key), real(projects / key))):   # by either spelling, as _scratch()
                slug = re.sub(r"[^A-Za-z0-9]", "-", top)
                for d in _login_dirs(Path.home()):
                    out += sorted(globbed(os.path.join(glob.escape(str(d / "projects")), glob.escape(slug) + "--claude-worktrees-*")))
    return out


@_snapshot(lambda: (POLICY, VERDICT_W, TEXT_ONLY))
def _scratch(name, repos, scopes):
    """The scope's sessions' scratch folders: Claude Code keeps one per start folder at
    `<tmp>/claude-<uid>/<slug>/` (the session's own folder and its work files below it), whose parent
    is no login's `projects/`, so scope_paths() never names it. One per live tree's slug, and each
    removed worktree's (`<slug>--claude-worktrees-<topic>`), as _gone_trees() reads a login's; never a
    sibling slug (`<slug>-site`), which would fence an open repo's own session from its scratch. The
    core's scope_match() matches these slugs and any `<slug>-…` in any path part (trim-cross-host D2,
    2026-10-28); the guard leaves a sibling open by choice, and keeps folders, as its walkers and globs
    need them. The root is Claude Code's: CLAUDE_CODE_TMPDIR, else `/tmp` (read in its 2.1.312 source,
    2026-10-29); SECRETS_GUARD_SCRATCH_ROOT names the whole root in tests."""
    root = os.environ.get("SECRETS_GUARD_SCRATCH_ROOT") or os.path.join(
        os.environ.get("CLAUDE_CODE_TMPDIR") or "/tmp", "claude-%d" % getattr(os, "getuid", lambda: 0)())
    projects, out = _path_key("projects", Path.home() / "projects"), []
    preal = real(projects)
    for key in _members(scopes.get(name), repos):
        if key in repos:
            # git names a worktree by its real path, a session by the folder it started in: a tree under
            # the projects folder's real path is also slugged under the folder as written (a linked one)
            for t in _trees(projects / key):
                forms = [str(t), real(t)]
                forms += [str(projects) + f[len(preal):] for f in forms[1:] if f.startswith(preal + os.sep)]
                out += [os.path.join(root, re.sub(r"[^A-Za-z0-9]", "-", f)) for f in forms]
            for top in dict.fromkeys((str(projects / key), real(projects / key))):
                slug = re.sub(r"[^A-Za-z0-9]", "-", top)
                out += sorted(globbed(os.path.join(glob.escape(root), glob.escape(slug) + "--claude-worktrees-*")))
    return list(dict.fromkeys(out))


def glob_reaches(pattern, base, cwd, r):
    """A Glob of `pattern` under `base` lists a name inside the rules' folders: its literal head is
    inside one, or holds one and the rest of the pattern descends into it (`**`, or a segment
    each step matches, one past the folder itself). A pattern that stops at a folder's own name
    lists only that name, which the registry already shows."""
    absolute, parts, head = pattern.startswith("/"), pattern.split("/"), []
    parts = parts[1:] if absolute else parts
    while parts and not any(c in parts[0] for c in "*?[{"):
        head.append(parts.pop(0))
    root = resolve(os.path.join("/" if absolute else (base or cwd), *head), cwd)
    if any(root == d or root.startswith(d + os.sep) for d in r.dirs):
        return True
    for d in r.present:
        if not d.startswith(root.rstrip(os.sep) + os.sep):
            continue
        rel = d[len(root.rstrip(os.sep)) + 1:].split(os.sep)
        for i, seg in enumerate(parts):
            if seg == "**":
                return True
            if i >= len(rel):
                return True
            if "{" not in seg and not fnmatch.fnmatchcase(rel[i], seg):   # a brace set: taken as a match
                break
    return False


def fence_what(tool, inp, cwd, r):
    """What the call would touch behind this fence, or None."""
    if tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        return f"{tool} of {path}" if inside(path, cwd, r) else None
    if tool == "Grep":
        path = inp.get("path") or cwd
        return f"Grep over {path}" if inside(path, cwd, r) or holds(path, cwd, r) else None
    if tool == "Glob":
        path, pattern = inp.get("path") or cwd, inp.get("pattern") or ""
        return f"Glob of {pattern} in {path}" if inside(path, cwd, r) or glob_reaches(pattern, path, cwd, r) else None
    if tool == "Bash":
        return bash_hit(inp.get("command") or "", cwd, r)
    if tool == "EnterWorktree":   # it would branch the scope's repo; a `name` alone branches the cwd's
        path = inp.get("path") or cwd
        return f"EnterWorktree into {path}" if inside(path, cwd, r) else None
    return None


class _Helpers:
    """This guard's own names, read live, for the files beside it: none imports the guard, whose second copy would
    forget that the budget ran out (TEXT_ONLY)."""
    def __getattr__(self, name: str) -> object:
        return globals()[name]


HELPERS = _Helpers()


# ---- a login's text stores (cr-s2-redo S4, 2026-12-24) ----
# Claude Code keeps every project's prompts, pastes, todos and edited files' old text here, a confidential scope's
# among them, and no file says whose it is. So where a scope is confidential they are closed to every session, one
# inside it included. Walled as the guarded folders are: `ls` and `stat` pass, a `cp` or `mv` into the login's own
# folder, or one above it, does not (it counts as a walk of it). Accepted misses: `git diff --no-index` and the like,
# a variable that holds the login's folder (`$d/history.jsonl` in a loop), names a `$(ls …)` hands a reader, `plans/` and
# `tasks/`. `sessions/`, `session-env/` and `shell-snapshots/` stay open: sessions look themselves up there.
LOGIN_STORES = ("history.jsonl", "file-history", "paste-cache", "todos")
_STORES = "|".join(map(re.escape, LOGIN_STORES))
# at the word's start or after `@`: a login under the home folder or the config-dir variable. Behind any other variable or `$(…)` the folder
# may be a repo's, whose own `.claude/todos` is its own: there the other three names alone
STORES_LITERAL = re.compile(
    r"(?:(?:^|@)(?:(?:~|\$HOME|\$\{HOME\b[^}]*\}|%s)/\.claude[^/\s'\"]*|\$CLAUDE_CONFIG_DIR|\$\{CLAUDE_CONFIG_DIR\b[^}]*\})/(?:%s)"
    r"|(?:\$\w+|\$\{[^}]*\}|[`)]|^)/\.claude[^/\s'\"]*/(?:%s))(?![A-Za-z0-9._-])" % (
        "|".join(re.escape(h) for o in own_homes() for h in dict.fromkeys((o, real(o)))), _STORES,
        "|".join(map(re.escape, LOGIN_STORES[:3]))), _CLI_FLAGS)
# code that joins a home to `/.claude/history.jsonl`; `todos` stays out, as above
STORES_CODE = re.compile(r"\.claude[^/\s'\"]*/(?:%s)(?![A-Za-z0-9._-])" % "|".join(map(re.escape, LOGIN_STORES[:3])), _CLI_FLAGS)
_TOKEN = r"[^\s\x00\ud800-\udfff'\"()\[\]{},;=<>|&`]"
STORES_CANDIDATE = re.compile(r"(?<!%s)%s*(?:%s)%s*" % (_TOKEN, _TOKEN, _STORES, _TOKEN), _CLI_FLAGS)   # from a token's start: a long one is read once
STORES_REASON = ("⛔ {what}: a login's prompt history, file history, pastes and todos hold every project's text, a "
                 "confidential scope's included, so no session's tools read them ({owner}, cr-s2-redo R9). What a session "
                 "of an open repo said is in its transcript, under the login's `projects/`. Copying a file into the "
                 "login's folder? Name the target file (`cp x <folder>/x`). Only naming the path? A commit message passes; "
                 "for a grep pattern or a PR body, pass the text in a file; a scripted edit goes through Edit. Don't retry in another shape.")


@_snapshot(lambda: (POLICY, VERDICT_W, TEXT_ONLY), union=True)
def login_stores() -> list:
    """Each store of every Claude login, there or not: its real path, and the path it was found by."""
    homes = dict.fromkeys([str(d) for d in _login_dirs(Path.home())] + claude_homes())
    return [p for found in _resolved([os.path.join(h, n) for h in homes for n in LOGIN_STORES], real, TEXT_ONLY) for p in found if not p.startswith("/dev/")]


def stores_rules() -> "Rules | None":
    if not any(isinstance(s, dict) and s.get("confidential") is True for s in _registry()[1].values()):
        return None
    return Rules(login_stores(), STORES_LITERAL, STORES_CANDIDATE, HARMLESS, files=True, code=STORES_CODE)


def fence_log(scope, tool, cwd, session, kind="in"):
    """One line in the log dir's fence.log; a log that cannot be written never stops the refusal. Never from a
    child whose parent gave up on it past the budget. Fallback logging could hit the same stalled filesystem."""
    if TEXT_ONLY or (VERDICT_W is not None and os.getppid() != PARENT):
        return
    # the child: written once its verdict is up the pipe, so a stall never drops it
    (LOG_LATER.append if VERDICT_W is not None else _fence_log_now)((scope, tool, cwd, session, kind))


LOG_LATER = []


def _fence_log_now(row):
    try:
        import secrets_door   # here, not at the top: a missing or broken copy costs the row alone
        secrets_door.log_row(_path_key("log-dir", Path.home() / ".local" / "state" / "regatta"), row)
    except (Exception, SystemExit):   # cq: broad-silent the refusal stands without its row
        pass


def door_ok(cmd, cwd, scope, r):
    """True when CMD is the exact shape of the fence's one door into SCOPE (secrets_door.py). Shut past the budget:
    it is judged by real paths. Shut too when that file is missing, broken or raises: the refusal stands."""
    if TEXT_ONLY:
        return False
    try:
        import secrets_door
        return secrets_door.door_ok(HELPERS, cmd, cwd, scope, r)
    except (Exception, SystemExit):   # cq: broad-except the door stays shut
        return False


def fence(data):
    """The refusal for a call that crosses a confidential scope's fence, either way, or None."""
    cwd = data.get("cwd") or os.getcwd()
    tool, inp = data.get("tool_name"), data.get("tool_input") or {}
    tp = data.get("transcript_path")
    if data.get("regatta_cli"):   # a vendor call (vendor_hook): judged by its CLI's session start, never its workdir
        st = data.get("regatta_start")
        fs = fences(cwd, None, [x for x in (st if isinstance(st, list) else [st]) if isinstance(x, str) and os.path.isabs(x)])
    else:
        fs = fences(cwd, tp if isinstance(tp, str) and os.path.isabs(tp) else None)
    for scope, r in fs:
        what = fence_what(tool, inp, cwd, r)
        if what and tool == "Bash" and door_ok(inp.get("command") or "", cwd, scope, r):
            continue   # the door: its brief flows in, and the tools print nothing of the node's
        if what:
            # a cwd in a scope's paths (the cd-in case, another scope's tree) is the scope's: never logged
            # a vendor's model names its cwd, so a glob or `$VAR/<repo>` there is the scope's too (inside())
            fence_log(scope, tool, "-" if any(_within(cwd, x.dirs) or inside(cwd, cwd, x) for _, x in fs)
                      or _within(cwd, fences.inner) else cwd,
                      data.get("session_id"))
            repos, scopes = _registry()
            anchor = next(iter(_members(scopes[scope], repos)), "")
            return FENCE_REASON.format(what=what, scope=scope, owner=OWNER, scopes=module_tool("wharf", "scopes"),
                                       anchor=str(_path_key("projects", Path.home() / "projects") / anchor))
    if tool == "Bash" and fences.within:
        import secrets_out   # here, never at the top of the hook: a broken copy costs the out kind, not every guard
        kind, sent, why, scope = secrets_out.judge(HELPERS, inp.get("command") or "", cwd, fences.within)
        if kind:
            fence_log(scope, sent, "-", data.get("session_id"), kind)
        return why
    return None


# ---- atlas's vault, for another vendor's session (the owner, 2026-11-06) ------------------------------------
# A Codex or Antigravity call (the payload carries vendor_hook's `regatta_cli`) that reads, writes or walks a path in
# atlas's vault (`atlas/vault`, the owner's records written in place) is denied, and so is running atlas's bulletin,
# which prints the vault's bulletin; bin/vendor-hooks' pointer names neither. A Claude session is never judged here.
# A session whose own workspace (`regatta_workspace`, as the CLI gave it) is in the vault is the owner's choice and
# passes. The vault is judged by the fence's engine (a `cd`, a glob, `$HOME`, a walk; a grep pattern, a commit
# message or a mention is text), the bulletin by bash_hit, with a closed list of reader and inspection verbs
# (`BULLETIN_HARMLESS`; like the rest of this file, an accident guard). It runs after the walls
# above, inside this guard's own subprocess and budget (vendor-no-vault's landing review, 2026-11-06: as a step
# before the guards it spent their deadline and turned a deny into an allow). Fails open where atlas is absent or
# names no vault; without the overlay, atlas's own default (`$XDG_DATA_HOME/atlas`) is the vault it walls. A builder session read the vault's layer files at its start, as the
# pointer then told it to.
ATLAS_LIB = os.path.join(os.path.dirname(TOOLS), "atlas", "lib")
BULLETIN_LITERAL = re.compile(r"(^|/)atlas/hooks/bulletin\.py$")
VAULT_REASON = ("⛔ {what}: {vault} is atlas's vault, {owner}'s private records — a {cli} session never reads, "
                "writes or runs from it, the bulletin included ({owner}, 2026-11-06). Work from the repo's AGENTS.md "
                "and the rules files the global pointer names; skip any file there that points into the vault.")
BULLETIN_REASON = ("⛔ {what}: runs atlas's bulletin, which prints {owner}'s private bulletin from atlas's vault — a "
                   "{cli} session never runs it ({owner}, 2026-11-06). A verb this guard does not know as a reader, a "
                   "redirect from or into it, or an interpreter naming it counts as a run: read it with cat, sed or "
                   "diff, and edit it with apply_patch.")


# The bulletin rule's harmless verbs, a closed list: a verb not on it that names the file counts as a run, so an
# unlisted runner (`arch`, `setsid`), a wrapper's option or a shell keyword left as the verb errs to a deny (the
# landing review's round 5, 2026-11-07: an open "everything but a run" predicate let 19 run shapes through). A
# find is harmless only while what it -execs is (`_exec_harmless`): a grep over a checkout passes, a python3 does not.
BULLETIN_HARMLESS = frozenset(READERS | {"git", "sed", "ls", "stat", "find", "diff", "cmp", "cp", "mv", "shasum",
                                         "sha1sum", "sha256sum", "md5", "md5sum", "file", "ruff", "pyflakes",
                                         "flake8", "pylint", "mypy"})


def atlas_vault():
    """atlas's vaults to wall, as a list: the config key's path, or with no key and no overlay atlas's XDG default
    (what vendor-hooks' pointer names), and atlaslib's `repo("vault")` last, which an environment override may move
    elsewhere (what atlas's own tools, the bulletin among them, then read); both are walled, so an override in the CLI's
    environment never opens the configured vault (the finish review, 2026-11-07). Empty: atlas absent, no key, a crash."""
    if TEXT_ONLY:
        return POLICY.get("atlas-vault", [])
    if not os.path.isfile(os.path.join(ATLAS_LIB, "atlaslib.py")):
        return []
    sys.path.insert(0, ATLAS_LIB)
    try:
        import atlaslib
        k = atlaslib.key("vault")
        # no key and no overlay: atlas's own XDG default, which vendor-hooks' pointer names, ahead of an override
        xdg = (Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share").expanduser() / "atlas"
               if not k and not atlaslib.overlay() else None)
        vs = [k[1] if k else xdg, atlaslib.repo("vault")]
    except Exception:
        return []
    finally:
        sys.path.remove(ATLAS_LIB)
    vs = list(dict.fromkeys(str(v) for v in vs if v))
    _remember(POLICY, VERDICT_W, "atlas-vault", vs)
    return vs


if VERDICT_W is not None and "regatta_cli" in (RAW or ""):
    atlas_vault()   # retained now, before the walls: a later stall keeps the vault wall


def _bulletins(cwd, own):
    """Every `atlas/hooks/bulletin.py` beside TOOLS, in a linked worktree of TOOLS's checkout, or in an ancestor of
    the call's cwd or workspace (`vendor-hooks` wires TOOLS from the main checkout, while a session works in a linked
    worktree whose relative `cd`, glob or `find . -exec` resolves there)."""
    cands = [os.path.join(os.path.dirname(TOOLS), "atlas", "hooks", "bulletin.py")]
    for t in _trees(Path(TOOLS).parent.parent):
        p = os.path.join(str(t), "modules", "atlas", "hooks", "bulletin.py")
        if there(p):
            cands.append(p)
    for r in [cwd, *(own if isinstance(own, list) else [])]:
        if not (isinstance(r, str) and r):
            continue
        e = os.path.abspath(expanduser(r))
        for base in dict.fromkeys((e, real(e))):
            for d in (Path(base), *Path(base).parents):
                for rel in (("modules", "atlas", "hooks", "bulletin.py"), ("atlas", "hooks", "bulletin.py")):
                    p = os.path.join(str(d), *rel)
                    if there(p):
                        cands.append(p)
    return _forms(cands)


def vault_wall(data):
    """The refusal for a vendor's call that touches atlas's vault or runs its bulletin, or None."""
    cli = data.get("regatta_cli")
    vs = atlas_vault() if cli else []
    if not vs:
        return None
    own = data.get("regatta_workspace") or []
    # a session whose workspace is in a vault is the owner's choice for that vault alone: each is exempted on its own,
    # so a workspace in an override's folder never opens the configured vault (the finish review's round 2)
    mine = lambda rl: bool(own) and all(isinstance(w, str) and _within(w, [rl], True) for w in own)
    pairs = [(v, real(expanduser(v))) for v in vs]
    bulletin_open = mine(pairs[-1][1])   # the bulletin prints repo("vault")'s, the list's last
    pairs = [(v, rl) for v, rl in pairs if not mine(rl)]
    if not pairs:
        return None
    vs, reals = [v for v, _ in pairs], [rl for _, rl in pairs]
    cwd = data.get("cwd") or os.getcwd()
    tool, inp = data.get("tool_name"), data.get("tool_input") or {}
    # a path behind a shell variable the hook never sees: `$P/<the vault's name>/…`, as fences() reads a scope's keys;
    # never a name a module folder beside this one has (atlas's own default vault is `…/atlas`, and `$M/atlas/…` is the
    # module, not the vault: the landing review's round 3, 2026-11-06)
    names = sorted(n for n in {*map(os.path.basename, reals), *(os.path.basename(expanduser(v).rstrip(os.sep)) for v in vs)}
                   if n and (TEXT_ONLY or not os.path.isdir(os.path.join(os.path.dirname(TOOLS), n))))
    literal = re.compile(r"\$\{?\w+\}?/(?:%s)(?:/|$)" % "|".join(map(re.escape, names))) if names else None
    what = fence_what(tool, inp, cwd, Rules(_forms(vs), literal, FENCE_CANDIDATE, FENCE_HARMLESS, fence=True))
    cli_name = {"codex": "Codex"}.get(cli, "Antigravity")
    if what:
        hit = next((rl for rl in reals if rl in what), reals[0])   # name the vault the hit fell in
        return VAULT_REASON.format(what=what, vault=hit, owner=OWNER, cli=cli_name)
    if tool == "Bash" and not bulletin_open and "bulletin" in (inp.get("command") or ""):
        what = bash_hit(inp.get("command") or "", cwd, Rules(
            _bulletins(cwd, own), BULLETIN_LITERAL, FENCE_CANDIDATE, BULLETIN_HARMLESS, files=True))
        if what:
            return BULLETIN_REASON.format(what=what, owner=OWNER, cli=cli_name)
    return None


def _deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}, ensure_ascii=False))


def main(raw=None):
    data = json.loads(sys.stdin.read() if raw is None else raw)
    if data.get("hook_event_name") != "PreToolUse":
        return
    cwd = data.get("cwd") or os.getcwd()
    tool, inp = data.get("tool_name"), data.get("tool_input") or {}
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        live = os.path.join(expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join("~", ".claude")), "settings.json")
        if path and resolve(path, cwd) == real(live):
            _deny(SETTINGS_REASON.format(tool=tool, owner=OWNER, cs=os.path.join(TOOLS, "bin", "claude-settings")))
            return
        try:
            hooked = bool(path) and resolve(path, cwd, follow=False) in cli_hooks_files()
        except Exception:
            hooked = False
        if hooked:
            _deny(CLI_HOOKS_REASON.format(tool=tool, path=path, owner=OWNER, vh=os.path.join(TOOLS, "bin", "vendor-hooks")))
            return
    if tool == "Bash":   # before the vault lookup: a Mac without Drive mounted is guarded too
        hit = sessionpipe_hit(inp.get("command") or "")
        if hit:
            _deny(SESSIONPIPE_REASON.format(what=hit, owner=OWNER, sheep=sheep(), front=FRONT or "its front end"))
            return
    try:   # the fence fails open on its own, so the secrets check below still runs
        why = fence(data)
    except (Exception, SystemExit):   # cq: broad-except a hook file beside this one may raise anything
        why = None
    if why:
        _deny(why)
        return
    def walls():   # each wall built as it is judged: one that cannot be built never costs the ones before it
        dirs = secrets_dirs()
        # NAS .env names need this wall even without a mounted Drive folder. Past the budget the Drive glob
        # is skipped too, so the wall stands by the vault names and .env names alone.
        if dirs or TEXT_ONLY or (NAS is not None and NAS.roots()):
            yield Rules(dirs, LITERAL, CANDIDATE, HARMLESS, env_names=True), REASON
        r = guarded_rules()
        if r:
            yield r, GUARDED_REASON
        yield cli_logins_rules(), CLI_LOGINS_REASON   # guarded dirs and the CLI logins: with or without Drive
        try:
            r = stores_rules()
        except Exception:   # cq: broad-except a wall that cannot be built costs itself, never vault_wall after it
            r = None
        if r:
            yield r, STORES_REASON
    for r, reason in walls():
        what = touches(tool, inp, cwd, r, data)
        if what:
            _deny(reason.format(what=what, owner=OWNER, road=_value_road(module_tool("regatta", "secrets"), OWNER)))
            return
    why = vault_wall(data)   # last: the walls above keep their time on a large command
    if why:
        _deny(why)


_CLAUDE_GREP_KEYS = frozenset({
    "pattern", "path", "glob", "output_mode", "-B", "-A", "-C", "context",
    "-n", "-i", "type", "head_limit", "offset", "multiline",
})


def _negation_ignores_exist(rp: str, held_raw: list) -> bool:
    """True when any .ignore/.rgignore along ancestors of rp or custody rows is untrusted or uses `!`."""
    dirs, seen = [], set()
    for p in [Path(rp), *Path(rp).parents, *(par for d in held_raw for par in Path(d).parents)]:
        s = str(p)
        if s not in seen:
            seen.add(s)
            dirs.append(p)
    for d in dirs:
        for ign in (".ignore", ".rgignore"):
            cand = d / ign
            try:
                if not os.path.lexists(str(cand)):
                    continue
                if cand.is_symlink():
                    return True
                text = cand.read_text(encoding="utf-8").lstrip("\ufeff")
            except (OSError, UnicodeDecodeError):
                return True
            if any(ln.lstrip().startswith("!") for ln in text.splitlines()):
                return True
    return False


def _nested_git_below(top: str, rows: list) -> bool:
    """A `.git` in a folder between `top` and a custody row: rg stops applying top's ignore lines there."""
    for d in rows:
        cur = d if os.path.isdir(d) and not os.path.islink(d) else os.path.dirname(d)
        while _fold(cur).startswith(_fold(top) + os.sep):
            if os.path.lexists(os.path.join(cur, ".git")):
                return True
            cur = os.path.dirname(cur)
    return False


def _anchor_grep_ok(path: str, cwd: str, r: Rules, inp: dict, data: dict | None) -> bool:
    """Narrow allow ONLY for Claude's own Grep without a `glob` on a clean git anchor root."""
    if not r.anchor_grep or (data and data.get("regatta_cli")) or inp.get("glob"):
        return False
    if not set(inp).issubset(_CLAUDE_GREP_KEYS) or os.environ.get("RIPGREP_CONFIG_PATH"):
        return False
    rp = resolve(path, cwd)
    held_raw = _held_rows_under(rp, r)
    if not held_raw or not may_look(rp):   # no allow from a root that may not be looked up
        return False
    try:
        has_exact_reg = any(ent.name == ".regatta" and ent.is_dir(follow_symlinks=False) for ent in os.scandir(rp))
    except OSError:
        return False
    if not has_exact_reg:
        return False
    reg_prefix = _fold(os.path.join(rp, ".regatta")) + os.sep
    if not all(_fold(d).startswith(reg_prefix) for d in held_raw):
        return False
    top_r = _git_clean_run(["rev-parse", "--show-toplevel"], rp)
    if top_r is None or top_r.returncode != 0:
        return False
    real_rp = os.path.realpath(rp)
    if _fold(os.path.realpath(top_r.stdout.decode("utf-8", "replace").strip())) != _fold(real_rp):
        return False
    if not _rg_reads_git_dir(real_rp) or _nested_git_below(real_rp, [os.path.realpath(d) for d in held_raw]):
        return False
    rels = []
    for d in held_raw:
        try:
            rel = os.path.relpath(d, real_rp).replace(os.sep, "/")
        except ValueError:
            return False
        if not (rel == ".regatta/comms.json" or rel.startswith(".regatta/comms-state/")):
            return False
        rels.append(rel)
    ls_r = _git_clean_run(["ls-files", "--cached", "-z"], real_rp)
    if ls_r is None or ls_r.returncode != 0:
        return False
    custody_roots = {_fold(".regatta/comms.json"), _fold(".regatta/comms-state")} | {_fold(s) for s in rels}
    state_prefix = _fold(".regatta/comms-state/")
    reg_exact = _fold(".regatta")
    for entry in ls_r.stdout.split(b"\0"):
        if not entry:
            continue
        fe = _fold(entry.decode("utf-8", "replace").rstrip("/"))
        if fe == reg_exact or fe in custody_roots or fe.startswith(state_prefix) or any(s.startswith(fe + "/") for s in custody_roots):
            return False
    ci_r = _git_clean_run(["check-ignore", "-z", "--stdin"], real_rp, b"".join(s.encode("utf-8") + b"\0" for s in rels))
    if ci_r is None or ci_r.returncode != 0:
        return False
    ignored = {_fold(x.decode("utf-8", "replace")) for x in ci_r.stdout.split(b"\0") if x}
    if not {_fold(s) for s in rels}.issubset(ignored):
        return False
    un_r = _git_clean_run(["ls-files", "--others", "--exclude-standard", "-z"], real_rp)
    if un_r is None or un_r.returncode != 0:
        return False
    for entry in un_r.stdout.split(b"\0"):
        if not entry:
            continue
        fe = _fold(entry.decode("utf-8", "replace"))
        if fe in custody_roots or fe.startswith(state_prefix):
            return False
    return not _negation_ignores_exist(real_rp, held_raw)


def touches(tool: str, inp: dict, cwd: str, r: Rules, data: dict | None = None) -> str | None:
    """What the call would read or write in the rules' folders, or None."""
    if tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        if inside(path, cwd, r):
            return f"{tool} of {path}"
    elif tool == "Grep":
        path = inp.get("path") or cwd
        if inside(path, cwd, r):
            return f"Grep over {path}"
        if holds(path, cwd, r) and not _anchor_grep_ok(path, cwd, r, inp, data):
            return f"Grep over {path}"
    elif tool == "Bash":
        return bash_hit(inp.get("command") or "", cwd, r)
    return None


if __name__ == "__main__":
    try:   # the tests: a lookup that never returns; a value that is no number stalls nothing and never skips main
        stall = float(os.environ.get("SECRETS_GUARD_STALL") or 0) if VERDICT_W is not None else 0
    except ValueError:
        stall = 0
    try:
        if stall > 0:
            time.sleep(min(stall, 3600))
        main(RAW)
    except Exception:  # cq: broad-silent the hook's boundary: fail open, see the docstring
        pass
    if VERDICT_W is not None:   # the child: its verdict up the pipe, then out
        try:
            data = (sys.stdout.getvalue() or ("\n" if LOG_LATER else "")).encode("utf-8", "replace")   # as _gate's stdout; a bare line: passed, said before a log that may stall
            while data:
                data = data[os.write(VERDICT_W, data):]
            if os.getppid() == PARENT:   # still waited for: the refusal's fence.log line, then EOF
                for row in LOG_LATER:
                    _fence_log_now(row)
        except BaseException:   # cq: broad-silent the child always reaches os._exit, a closed pipe (the parent gave up) included
            pass
        finally:
            os._exit(0)
    sys.exit(0)
