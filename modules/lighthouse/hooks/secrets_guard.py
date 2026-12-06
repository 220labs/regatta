#!/usr/bin/env python3
"""secrets_guard — Drive's _secrets folder is closed to agents: no reads, no writes; links allowed.

Since 2026-10-18 the vaults' `_contacts` the same way (docs/work-contacts-2026-10-18.md): work
contact books, third parties' phone numbers, read by the messaging tool in its own process.

The owner, 2026-09-25: read-only at first, then "agents don't need reads in secrets either. They
are passed via .env to whichever apps need them … But agents should be able to symlink to them."

A PreToolUse hook on Read|Grep|Glob and Edit|Write|NotebookEdit|Bash, installed user-wide (the
overlay's `bootstrap.sh --hooks`, or this plugin's hooks.json). The folder holds every repo's
`.env`, and a repo's `.env` is a symlink into it (the home repo's docs/secrets-2026-09-24.md).
Apps read their values themselves through that link — `python3 scripts/ha.py …` never names the
file, so it is never stopped here. Values go in by the owner's hand.

Which folders: `_secrets` and `_contacts` in every Google Drive shared drive this Mac mounts (a
shared drive is a vault when it holds one). Their names, for a path the hook cannot resolve (a
shell variable it never sees), are those shared drives' plus the config dir's `lighthouse/vaults`
(one per line), checked only while at least one such folder is mounted: with none mounted the hook
lets everything through, as the files are then not on this Mac (B9 review). No core is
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
scope, counting only the scope's folders this Mac has. A word the shell would expand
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
(`fd`, `mdfind`); a session folder of a subfolder of a checkout (`<slug>-<sub>`, which a sibling
repo's name would also match), in the login dirs and the temp folder alike; a scratch slug over 200
characters, which Claude Code cuts and hashes; a confidential session's scratch under another
`CLAUDE_CODE_TMPDIR` than this session's (none set here today).

The fence has one door (since 2026-10-31, fence-start-door): its refusal says "do that work in a session
started inside the scope", and nothing outside could start one. An attended session outside a scope may
run exactly `pickup seed TOPIC --file BRIEF --no-start --repo REPO` (BRIEF outside the scope) and
`dispatch BRANCH --next --repo REPO`, REPO a checkout of the scope's repos, as one simple command with no
operator, redirection, substitution, variable or glob (`door_ok`). Write-in only: wharf-runs' bin/door.py,
which both tools run first, keeps every word they print inside the node and shows a summary of names,
counts and the branch, and puts the run on the scope's own login. Border row 50
(docs/confidential-reach-border-2026-10-26.md).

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

The same decisions reach a Codex or Antigravity session through hooks/vendor_hook.py, which turns that CLI's
PreToolUse payload into this one's and this answer into that CLI's (bin/vendor-hooks writes the entries).

Fails open: an error in here lets the call through rather than blocking every tool in every
session. Tests: tests/hooks.sh, "secrets_guard" and "the fence"; tests/parity.sh, each rule per CLI.
"""
import fnmatch
import functools
import glob
import itertools
import json
import os
import pwd
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

CONFIG = os.path.expanduser(os.environ.get("REGATTA_CONFIG") or os.path.join("~", ".config", "regatta"))


def _regatta_config():
    return os.path.expanduser(os.environ.get("REGATTA_CONFIG") or os.path.join("~", ".config", "regatta"))


def _regatta_state():
    return os.path.expanduser(os.environ.get("REGATTA_STATE") or os.path.join("~", ".local", "state", "regatta"))


STATE = _regatta_state()


def config_lines(name):
    """The config dir's `<name>`: its non-blank lines, or [] (the core's reader, kept here so the
    guard needs no core)."""
    try:
        with open(os.path.join(CONFIG, name), encoding="utf-8-sig") as f:
            return [l.strip() for l in f if l.strip()]
    except (OSError, UnicodeDecodeError):
        return []


OWNER = (config_lines("regatta/owner") or ["the owner"])[0]
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # this module, for claude-settings' path
REASON = ("⛔ Drive's _secrets folder is closed to agents — no reads, no writes ({owner}, "
          "2026-09-25): {what}. Apps read their values themselves through the repo's .env "
          "link: run the app, don't open the file. Linking to it is fine (`ln -s`), and so are "
          "`ls`, `stat`, `readlink` and `test`. A value goes in by {owner}'s hand: name the key and "
          "the file and ask. The _contacts folder (work contact books, phone numbers) is closed "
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
# _contacts (2026-10-18, docs/work-contacts-2026-10-18.md): third parties' phone numbers, read by
# the messaging tool in its own process, never by an agent's tool — a Read would put a colleague's
# number in a transcript, on any login, the employer seats included.
FOLDERS = ("_secrets", "_contacts")
DRIVE_GLOB = os.path.join(os.path.expanduser("~"), "Library", "CloudStorage", "GoogleDrive-*", "Shared drives", "*")


def mounted():
    """The guarded folders on this Mac's Drive: each shared drive's `_secrets` and `_contacts`."""
    return [d for f in FOLDERS for d in glob.glob(os.path.join(DRIVE_GLOB, f))]


VAULTS = sorted(set(config_lines("lighthouse/vaults")) | {os.path.basename(os.path.dirname(d)) for d in mounted()})
LITERAL = re.compile(r"(^|/)(%s)/(%s)(/|$)" % ("|".join(map(re.escape, VAULTS)), "|".join(FOLDERS))) if VAULTS else None
CANDIDATE = re.compile(r"[^\s'\"()\[\]{},;=<>|&`]*(?:\.env|_secrets|_contacts)[^\s'\"()\[\]{},;=<>|&`]*")
SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
# A heredoc's opener: `<<EOF`, `<<-EOF`, `<<'EOF'`, `<<"END-DOC"`, `<<\EOF`, `<<EOF.md`. Groups:
# 1 the dash, 2 a quote and 3 the quoted delimiter, 4 a backslash and 5 the bare one.
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(?:(['\"])([^'\"\s]+)\2|(\\?)([A-Za-z_][A-Za-z0-9_.-]*))")
# rtk (a token-filtering CLI) runs the command after it: `rtk grep -r` walks as grep does (2026-11-17).
WRAPPERS = {"sudo", "command", "env", "nohup", "time", "exec", "nice", "xargs", "rtk"}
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
# GNU sed's s///e flag and `e` command run a shell; BSD sed has neither. An s command's own text
# is set aside first, then /regex/ addresses, so `s/sessionpipe install/x/` is no `e`.
SED_S = re.compile(r"s([^\w\s\\])(?:\\.|(?!\1).)*\1(?:\\.|(?!\1).)*\1([A-Za-z0-9]*)", re.S)
SED_E = re.compile(r"(?:^|[;\n{}!0-9$,])\s*e(?:[\s;}]|$)")
# Interpreter options that take the next word as their value (python -W/-X, node -r/--require,
# ruby -I/-r), so that word is not taken for the script.
INTERP_VALUE_OPTS = {"-W", "-X", "-Q", "-r", "-I", "--require", "--import", "--loader", "--experimental-loader"}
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
                      "`gh pr create --body-file <file>`).")


def secrets_dirs():
    override = os.environ.get("SECRETS_GUARD_DIR")   # the tests
    return [os.path.realpath(d) for d in ([override] if override else mounted())]


# `lighthouse/guarded-dirs` (the docstring): absolute after `~`; a relative line would name a different
# folder from every cwd, so it is dropped rather than guessed
GUARDED = [os.path.realpath(p) for p in (os.path.expanduser(l) for l in config_lines("lighthouse/guarded-dirs"))
           if os.path.isabs(p)]
GUARDED_REASON = ("⛔ {what}: that folder is closed to agents (the config dir's `lighthouse/guarded-dirs`) — a "
                  "credential only its own job reads, the operations desk's token among them ({owner}'s D5-A, "
                  "2026-10-26). Run the job that reads it; a value goes in by {owner}'s hand, over ssh. "
                  "`ls`, `stat` and `test` are fine. Don't retry in another shape.")


def _tail(d):
    """The part of a guarded folder a command behind a variable still spells: below the config dir
    (`lighthouse/secrets`), else its last two names."""
    cfg = os.path.realpath(CONFIG)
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
    re.escape(os.path.realpath(CONFIG)),
]))
_RIG_STATE_PREFIXES = "|".join(dict.fromkeys([
    r"\.local/state/regatta",
    r"\$\{?REGATTA_STATE(?::-[^}\s'\"]*)?\}?",
    re.escape(os.path.normpath(STATE)),
    re.escape(os.path.realpath(STATE)),
]))
MAIL_RIGS = ("gmail-rig", "outlook-rig")
_MAIL_RIG = r"(?:gmail-rig|outlook-rig)/[^/\s'\"]+"
_COMMS_STATE = r"comms/(?:[^/\s'\"]+/proposals\.json|salt)"
_DISCORD_CHANNEL_DIRS = ([os.path.expanduser(os.environ["DISCORD_STATE_DIR"])]
                         if os.environ.get("DISCORD_STATE_DIR") else [])
if os.environ.get("CLAUDE_CONFIG_DIR"):
    _DISCORD_CHANNEL_DIRS.append(os.path.join(os.path.expanduser(os.environ["CLAUDE_CONFIG_DIR"]), "channels", "discord"))
_DISCORD_STATE_PREFIXES = "|".join(dict.fromkeys([
    r"(?:\.claude[^/\s'\"]*|\$\{?CLAUDE_CONFIG_DIR\}?|claude-profiles/[^/\s'\"]+/home)/channels/discord",
    r"\$\{?DISCORD_STATE_DIR(?::-[^}\s'\"]*)?\}?",
    *[re.escape(resolve(p)) for p in _DISCORD_CHANNEL_DIRS for resolve in (os.path.normpath, os.path.realpath)],
]))
CLI_LOGINS_LITERAL = re.compile(
    r"(?:^|/)(?:(?:\.claude[^/\s'\"]*|\$\{?CLAUDE_CONFIG_DIR\}?|claude-profiles/[^/\s'\"]+/home)/\.oauth-token"
    r"|(?:\.codex[^/\s'\"]*|\$\{?CODEX_HOME\}?|codex-accounts/[^/\s'\"]+/home)/auth\.json"
    r"|(?:\.gemini|\$\{?GEMINI_CLI_HOME\}?)/(?:[^\s'\"]*/)?(?:" + _AG_NAMES + r")"
    r"|(?:" + _DISCORD_STATE_PREFIXES + r")/\.env"
    r"|(?:" + _RIG_CFG_PREFIXES + r")/(?:discord-rig/bot\.json|telegram-rig/(?:" + _TG_CFG_NAMES + r")|"
    + _MAIL_RIG + r"/client\.json|comms/book\.json)"
    r"|(?:" + _RIG_STATE_PREFIXES + r")/(?:telegram-rig/(?:" + _TG_STATE_NAMES + r")|"
    + _MAIL_RIG + r"/token\.json|" + _COMMS_STATE + r")"
    r"|\.regatta/(?:comms\.json|comms-state/(?:" + _MAIL_RIG + r"/(?:client|token)\.json|"
    + _COMMS_STATE + r")))(?=$|[\s'\"])"
)
CLI_LOGINS_CANDIDATE = re.compile(
    r"[^\s'\"()\[\]{},;=<>|&`]*(?:\.oauth-token|auth\.json|" + _AG_NAMES + "|" + _TG_CFG_NAMES + "|" + _TG_STATE_NAMES
    + r"|\.env|client\.json|token\.json|book\.json|comms\.json|proposals\.json|salt)[^\s'\"()\[\]{},;=<>|&`]*"
)
CLI_LOGINS_REASON = ("⛔ {what}: a coding CLI's own login (Claude's .oauth-token, Codex's auth.json, Antigravity's oauth_creds.json and token files, "
                     "telegram-rig's bot.json, api.json and user.session), discord-rig's bot.json or the Discord channel's .env, a mail rig's client or token, "
                     "or comms' book, proposed contacts or hash key is "
                     "closed to agents of every CLI — it is the account itself, and a transcript that holds it "
                     "leaves with the session. The CLI reads it in its own process: `codex login status`, "
                     "`account limits`, `telegram-rig check`. A login goes in by {owner}'s hand (`codex login`, `account-tokens`, "
                     "`telegram-rig bot set`, `api set`, `login`). Only naming the path? A commit message "
                     "passes; for a grep pattern, a PR body or a note, put the text in a file and pass "
                     "the file (`grep -f`, `--body-file`, `git commit -F`). Use the rig's or comms' verbs to work "
                     "with mail and contacts. Don't retry in another shape.")


def claude_homes():
    """Every Claude home this Mac may have whose `.oauth-token` is guarded, without importing the core."""
    homes = set()
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        homes.add(os.path.expanduser(os.environ["CLAUDE_CONFIG_DIR"]))
    for h in own_homes():
        homes.add(os.path.join(h, ".claude"))
        homes |= set(glob.glob(os.path.join(h, ".claude-*")))
    orca = os.environ.get("ACCOUNT_ORCA_DATA") or os.path.join(os.path.expanduser("~"), "Library", "Application Support", "orca")
    homes |= set(glob.glob(os.path.join(orca, "claude-profiles", "*", "home")))
    return sorted(h for h in homes if h)


def codex_homes():
    """Every Codex home this Mac may have (the docstring); registry homes found by their shape, without the core."""
    home = os.path.expanduser("~")
    homes = {os.environ.get("CODEX_HOME") or "", os.path.join(home, ".codex")}
    homes |= set(glob.glob(os.path.join(home, ".codex-*")))
    # Orca's own data folder only (lighthouse's `account`, ORCA_DATA): a glob over every app's folder lstat'd
    # TCC-guarded ones on every tool call (the finish review, 2026-10-31); another app's login, spelled, still
    # meets CLI_LOGINS_LITERAL by its `codex-accounts/<id>/home` shape
    orca = os.environ.get("ACCOUNT_ORCA_DATA") or os.path.join(home, "Library", "Application Support", "orca")
    homes |= set(glob.glob(os.path.join(orca, "codex-accounts", "*", "home")))
    return sorted(h for h in homes if h)


def own_homes():
    """`~` and the user's own home by uid. A Linux agy build turn moves HOME to its scratch box while it runs
    as its builder user (never the node's own, D1-B), whose native sign-in and hooks then sit outside `~` at the
    same uid."""
    homes = [os.path.expanduser("~")]
    try:
        homes.append(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):
        pass
    return [h for i, h in enumerate(homes) if h and h not in homes[:i]]


def ag_home():
    # Linux agy ignores GEMINI_CLI_HOME; guard its native home and hook file even with an override set.
    return ((None if sys.platform.startswith("linux") else os.environ.get("GEMINI_CLI_HOME"))
            or os.path.join(os.path.expanduser("~"), ".gemini"))


def cli_logins():
    """The CLI login files and rig credentials on this Mac (the docstring), real paths: Claude's .oauth-token
    in each Claude home. agy's fallback files sit in its home or a folder or two below it (one per product:
    `antigravity-cli/`, a plugin's own). Gemini CLI still reads GEMINI_CLI_HOME on Linux, where agy reads the
    native home, so both homes are guarded. telegram-rig's bot.json and api.json sit in the config dir and
    user.session in the state dir. The mail rigs and comms use the config/state dirs and confidential scopes'
    anchor checkouts. Discord's bot.json uses the config dir; the channel's .env uses its state-dir
    override or a Claude home, including the native home under a moved HOME."""
    files = [os.path.join(h, ".oauth-token") for h in claude_homes()]
    files += [os.path.join(h, "channels", "discord", ".env") for h in claude_homes()]
    files += [os.path.join(h, ".claude", "channels", "discord", ".env") for h in own_homes()]
    if os.environ.get("DISCORD_STATE_DIR"):
        files.append(os.path.join(os.path.expanduser(os.environ["DISCORD_STATE_DIR"]), ".env"))
    files += [os.path.join(h, "auth.json") for h in codex_homes()]
    homes = {os.path.join(h, ".gemini") for h in own_homes()} | {os.environ.get("GEMINI_CLI_HOME") or ag_home()}
    for ag in homes:
        for n in AG_LOGINS:
            files += [os.path.join(ag, n)] + glob.glob(os.path.join(ag, "*", n)) + glob.glob(os.path.join(ag, "*", "*", n))
    for cfg in {_regatta_config()} | {os.path.join(h, ".config", "regatta") for h in own_homes()}:
        files.append(os.path.join(cfg, "discord-rig", "bot.json"))
        files += [os.path.join(cfg, "telegram-rig", n) for n in TG_CONFIG_LOGINS]
        files += [os.path.join(cfg, "comms", "book.json")]
        for rig in MAIL_RIGS:
            files += glob.glob(os.path.join(glob.escape(cfg), rig, "*", "client.json"))
    for st in {_regatta_state()} | {os.path.join(h, ".local", "state", "regatta") for h in own_homes()}:
        files += [os.path.join(st, "telegram-rig", n) for n in TG_STATE_LOGINS]
        files += comms_state_logins(st)
    files += anchor_logins()
    return sorted({os.path.realpath(f) for f in files if os.path.lexists(f)})


def anchor_logins() -> list:
    """Each confidential scope's anchor custody files, real paths. The book's anchor is the FIRST member,
    even when it is not cloned. Inside sessions also need these rows: the scope fence deliberately opens
    their own scope to them. An error reading one scope drops that scope's rows alone, never another's
    or the guard's other walls (the S4 landing review: a NUL in a member name raised here and the hook's
    fail-open handler let a `_secrets` read through)."""
    try:
        repos, scopes = _registry()
        projects = _path_key("projects", Path.home() / "projects")
    except Exception:   # cq: broad-except any failure drops only these rows
        return []
    out = []
    for sc in scopes.values():
        try:
            if not isinstance(sc, dict) or sc.get("confidential") is not True:
                continue
            members = _members(sc, repos)
            if not members:
                continue
            base = projects / members[0] / ".regatta" / "comms-state"
            rows = comms_state_logins(str(base)) + [str(base.parent / "comms.json")]
            for rig in MAIL_RIGS:
                rows += glob.glob(os.path.join(glob.escape(str(base)), rig, "*", "client.json"))
            out += [os.path.realpath(f) for f in rows if os.path.lexists(f)]
        except Exception:   # cq: broad-except one scope's failure drops only its rows
            continue
    return out

def comms_state_logins(state: str) -> list:
    """Mail credentials and contact data in either the state dir or a scope's own state root."""
    return ([os.path.join(state, "comms", "salt")]
            + glob.glob(os.path.join(glob.escape(state), "comms", "*", "proposals.json"))
            + [p for rig in MAIL_RIGS for p in glob.glob(os.path.join(glob.escape(state), rig, "*", "token.json"))])


def cli_logins_rules():
    return Rules(cli_logins(), CLI_LOGINS_LITERAL, CLI_LOGINS_CANDIDATE, HARMLESS, files=True)


CLI_HOOKS_REASON = ("⛔ {tool} of {path} is refused: a coding CLI's own hooks and trust file hold the entries that "
                    "make its sessions meet these guards (lighthouse's vendor-hooks). Change them with "
                    "`{vh} apply` (it rewrites ours where they stand), or tell {owner} what should change and why; "
                    "Codex's config.toml (its model, MCP servers, profiles) is {owner}'s to edit at a terminal.")


def cli_hooks_files():
    """Real paths of each CLI's hooks and trust files, there or not (a Write may create one)."""
    out = [os.path.join(h, n) for h in codex_homes() for n in ("hooks.json", "config.toml")]
    out += [os.path.join(g, "config", "hooks.json") for g in {ag_home()} | {os.path.join(h, ".gemini") for h in own_homes()}]
    return {os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p)) for p in out}


class Rules:
    """What one wall refuses: its folders (real paths), the raw-text pattern for a path the hook
    cannot resolve, the token pattern code is judged by, the verbs that never open a file, and —
    the fence only — whether a command after a `cd` into a folder counts as touching it, git
    judged by the tree it runs in and a grep's pattern taken as text."""

    def __init__(self, dirs, literal, candidate, harmless, fence=False, files=False):
        self.dirs, self.literal, self.candidate, self.harmless, self.fence = dirs, literal, candidate, harmless, fence
        self.files = files   # the wall's entries are files (the CLI logins): a word the shell expands is judged by its matches
        self.present = [d for d in dirs if os.path.lexists(d)] if fence else dirs


def resolve(path, cwd, follow=True):
    p = os.path.expanduser(os.path.expandvars(path))
    if not os.path.isabs(p):
        p = os.path.join(cwd, p)
    if follow:
        return os.path.realpath(p)
    return os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))


def inside(path, cwd, r, follow=True):
    if not path:
        return False
    if r.literal and r.literal.search(path):
        return True
    if r.files and any(c in path for c in "*?["):   # `cat ~/.codex/auth*`: each match judged, the file itself included
        if any(resolve(hit, cwd, follow) in r.dirs for hit in expand(path, cwd)):
            return True
    if r.fence and any(c in path for c in "*?["):   # a word the shell expands: `cat <projects>/*/memory/x.md`
        # a match below a fenced folder; the folder's own name is a name, as glob_reaches() lets a Glob
        # of the repos' names pass (`ls -d <projects>/*`, `for r in <projects>/*/`); a walker counts it (fence_hit)
        for hit in expand(path, cwd):
            if any(x.startswith(d + os.sep) for x in (resolve(hit, cwd, follow),) for d in r.dirs):
                return True
    p = resolve(path, cwd, follow)
    # A relative filename is still closed before creation, when discovery has no entry for it.
    if r.files and r.literal and r.literal.search(p):
        return True
    return any(p == d or p.startswith(d + os.sep) for d in r.dirs)


def holds(path, cwd, r):
    """path is a folder one of the rules' folders sits somewhere under. The fence counts only the
    folders this Mac has: a scope's checkout on another Mac leaves `find <projects>` alone here."""
    p = resolve(path, cwd)
    return any(d.startswith(p.rstrip(os.sep) + os.sep) for d in (r.present if r.fence else r.dirs))


def expand(word, cwd):
    """The shell's matches of a word with `*?[` (at most 2000), else the word itself."""
    if not any(c in word for c in "*?["):
        return [word]
    e = os.path.expanduser(os.path.expandvars(word))
    return list(itertools.islice(glob.iglob(e if os.path.isabs(e) else os.path.join(cwd, e)), 2000)) or [word]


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


def segments_with_seps(cmd):
    """[(simple command's words, the separator token before it — '' for the first)]."""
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
            seg, sep = [], clean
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


SHELL_OPS = {";", "&", "&&", "|", "||", "|&"}
QUOTED_PARENS = {"(", ")", "<(", ">("}
JOIN_NEVER = {"find", "test", "["}


def code_hit(verb, code, cwd, r, depth):
    """A heredoc body or `-c` string: shell code is judged as a command, other code by the
    paths it names."""
    if verb in SHELL:
        return bash_hit(code, cwd, r, depth + 1) if depth < 3 else None
    if r.files:
        # A file wall judges all code text, comments included, without parsing a language.
        # Code punctuation can end a path; an absolute path may start anywhere in code.
        # The shell's literal retains its own boundaries.
        if r.literal:
            pattern = r.literal.pattern.removeprefix(r"(?:^|/)")
            pattern = pattern.replace(r"(?=$|[\s'\"])", r"(?![A-Za-z0-9._-])")
            hit = re.search(pattern, code, r.literal.flags)
            if hit:
                return f"`{verb}` code that names {hit.group()}"
        home = os.path.realpath(os.path.expanduser("~")).rstrip(os.sep) + os.sep
        for path in r.dirs:
            forms = [path]
            if path.startswith(home):
                forms += [prefix + os.sep + path[len(home):] for prefix in ("~", "$HOME")]
            for c in forms:
                if c in code:
                    return f"`{verb}` code that names {c}"
    for c in r.candidate.findall(code):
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
GREP_NO_PATTERN = {"--files", "--type-list"}
# The greps that recurse with no -r, and read the cwd when given no path.
WALKS_BY_DEFAULT = {"rg", "ag", "ack"}
# Walkers that walk the cwd when handed no path (find on macOS needs one).
CWD_WALKERS = {"grep", "egrep", "fgrep", "ls", "du", "tree"} | WALKS_BY_DEFAULT
# Copiers walk their sources, never their target (`cp x <projects>/` copies one file in).
COPIERS = {"cp", "ditto", "rsync", "scp"}
RECURSE_FLAG = re.compile(r"^(-[A-Za-z0-9]*[rR]|--recursive$|--dereference-recursive$|--directories=recurse$)")
# Options whose value is the next word, not a path: rg's and grep's globs, types, counts, context.
WALK_VALUE_OPTS = {"-g", "--glob", "--iglob", "-t", "-T", "--type", "--type-not", "--include", "--exclude",
                   "--exclude-dir", "-f", "--file", "--ignore-file", "-m", "--max-count", "-A", "-B", "-C",
                   "-e", "--regexp", "--max-depth", "-d"}


def fence_walks(verb, opts):
    """The command walks a tree (so a folder that holds the scope counts as touching it)."""
    if verb in ("grep", "egrep", "fgrep", "rm", "chmod", "chown"):
        return any(RECURSE_FLAG.match(o) for o in opts)
    if verb == "ls":
        return any(re.match(r"^(-[A-Za-z0-9]*R|--recursive$)", o) for o in opts)
    if verb == "cp":
        return any(re.match(r"^(-[A-Za-z0-9]*[rRa]|--recursive$|--archive$)", o) for o in opts)
    return verb in {"find", "du", "tree", "tar", "zip", "ditto", "rsync", "scp"}   # rg, ag, ack: unless they read a pipe


def walk_paths(verb, rest):
    """The words a walker walks: find's before its expression, else every word that is not an
    option or an option's value."""
    if verb == "find":
        out = []
        for w in rest:
            if w.startswith(("-", "(", "!")) and w not in ("-H", "-L", "-P"):
                break
            if not w.startswith("-"):
                out.append(w)
        return out
    out, skip = [], False
    for w in rest:
        if skip:
            skip = False
        elif w in WALK_VALUE_OPTS:
            skip = True
        elif not w.startswith("-"):
            out.append(w)
    return out


def _find_depth(rest):
    """find's -maxdepth, or None."""
    for i, w in enumerate(rest[:-1]):
        if w == "-maxdepth" and rest[i + 1].isdigit():
            return int(rest[i + 1])
    return None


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
        hit = next((t for t in trees for m in expand(t, cwd) if inside(m, cwd, r)), None) or (cwd if inside(cwd, cwd, r) else None)
        return (f"`git` in {hit}" if hit else ""), args
    if verb not in r.harmless and inside(cwd, cwd, r):
        return f"`{verb}` in {cwd}", args
    if verb in r.harmless:   # echo and printf print what a glob expands to: the scope's file names
        hit = next((a for a in args if any(c in a for c in "*?[") and inside(a, cwd, r)), None)
        return (f"`{verb}` of {hit}" if hit else None), args
    opts = [w for w in rest if w.startswith("-")]
    if (verb in GREPS and args and not any(GREP_PATTERN_OPT.match(o) for o in opts)
            and not (GREP_NO_PATTERN & set(opts))):
        args = args[1:]   # the pattern: text that may name a path, never a file it opens
    walks = fence_walks(verb, opts) or (verb in WALKS_BY_DEFAULT and not piped and "-" not in rest
                                        and not NO_WALK & set(opts))
    if walks or (verb == "ls" and not any(re.match(r"^-[A-Za-z0-9]*d", o) for o in opts)):
        # an option's value (`-g '*.md'`, `-m 5`, `-e x`) is no path: the walked folders are the
        # words that exist, each glob expanded, a copier's sources only; none, and a walker that
        # defaults to it walks the cwd
        words = walk_paths(verb, rest)
        if verb in GREPS and words and not any(GREP_PATTERN_OPT.match(o) for o in opts) and not (GREP_NO_PATTERN & set(opts)):
            words = words[1:]
        if verb in COPIERS:
            words = words[:-1]
        found = [m for a in words for m in expand(a, cwd) if os.path.lexists(resolve(m, cwd))]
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
        if walks and (verb in CWD_WALKERS or (verb == "find" and not words)) and not any(os.path.isdir(resolve(m, cwd)) for m in found) and holds(cwd, cwd, r):
            return f"`{verb}` over {cwd}, which holds the folder", args
    return None, args


def _exec_harmless(rest, harmless):
    """A `find`'s -exec/-execdir/-ok/-okdir commands are each one whose verb is in `harmless` (none is too).
    Only a rule whose harmless verbs name `find` asks (the bulletin's): there a find that runs nothing, or
    runs a grep, is no run of its file, while `-exec python3 {}` is judged as the walk it is."""
    for i, w in enumerate(rest[:-1]):
        if w in ("-exec", "-execdir", "-ok", "-okdir") and os.path.basename(rest[i + 1]) not in harmless:
            return False
    return True


def bash_hit(cmd, cwd, r, depth=0):
    """What the command would read or write in the rules' folders, or None."""
    cmd, bodies = split_heredocs(cmd)
    for line, body, _ in bodies:   # a body is data unless an interpreter or a shell reads it
        try:
            seg = next((s for s in segments(line) if any(t.startswith("<<") for t in s)), [])
        except ValueError:
            seg = line.split()
        verb = verb_of(seg)
        if INTERPRETER.match(verb) or verb in SHELL or verb == "eval":
            hit = code_hit(verb, body, cwd, r, depth)
            if hit:
                return hit
    if depth < 3:   # $(…) and backticks run even inside double quotes; not inside single ones
        for m in SUBST.finditer(blank_single_quoted(cmd)):
            hit = bash_hit(m.group(1) or m.group(2) or "", cwd, r, depth + 1)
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
            hit = code_hit("sh", " ".join(words), cwd, r, depth)
            if hit:
                return hit
        opts = [w for w in rest if w.startswith("-")]
        args = [w for w in rest if not w.startswith("-")]
        if verb == "cd" or (r.fence and verb == "pushd"):   # the fence takes a glob's first match, as the shell does
            cwd = resolve(expand(args[0], cwd)[0] if r.fence else args[0], cwd) if args else os.path.expanduser("~")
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
            hit = code_hit("sh", " ".join(rest), cwd, r, depth)
            if hit:
                return hit
        if INTERPRETER.match(verb) or verb in SHELL or verb == "eval":
            code = [rest[j + 1] for j, o in enumerate(rest[:-1]) if re.match(r"^-[A-Za-z]*[ce]$", o)]
            for c in (code if verb != "eval" else rest + [" ".join(rest)]):
                hit = code_hit("sh" if verb == "eval" else verb, c, cwd, r, depth)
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


def _is_script(word):
    """A command word that names a script by its path (`bin/memo`, `<home>/…/hooks/bulletin.py`), not a
    system tool or one that runs its arguments as a command."""
    base = os.path.basename(word)
    return ("/" in word and not _tool(word) and not os.path.expanduser(word).startswith(SYSTEM_DIRS)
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
    if base and os.path.isfile(os.path.join(os.path.expanduser(base[0]), "modules", module, "bin", name)):
        return os.path.join(os.path.expanduser(base[0]), "modules", module, "bin", name)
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
# Every refusal appends one line to the log dir's fence.log — time, scope, tool, cwd, session — and
# never the path asked for: the weekly dream reads that log (G3), and a file name inside the scope is
# the scope's.

def _registry():
    """(repos, scopes), as the core's scope_registry(): ({}, {}) when the registry cannot be read."""
    p = os.environ.get("CLAUDE_REPOS_JSON") or os.path.join(CONFIG, "wharf", "repos.json")
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        repos, scopes = d.get("repos") or {}, d.get("scopes") or {}
        return (repos, scopes) if isinstance(repos, dict) and isinstance(scopes, dict) else ({}, {})
    except (OSError, ValueError, AttributeError):
        return {}, {}


def _path_key(name, default):
    v = (config_lines("regatta/" + name) or [""])[0]
    return Path(v).expanduser() if v and os.path.isabs(os.path.expanduser(v)) else default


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
            return json.loads(Path(p).read_text())
        except Exception:
            return None
    orca = os.environ.get("ACCOUNT_ORCA_FILE") or str(home / ".claude" / "account-orca.json")
    try:
        f = os.environ.get("ACCOUNTS_FILE") or os.path.join(CONFIG, "lighthouse", "accounts.json")
        rows = json.loads(Path(f).read_text(encoding="utf-8")).get("accounts") or []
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
    return [d for d in out if d.is_dir()]


@functools.lru_cache(maxsize=None)   # scope_paths() and _scratch() both ask, once per hook call
def _trees(top):
    """[Path] — a checkout and every `git worktree list` entry, one per real folder, the first form kept."""
    trees = [top]
    try:
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_TERMINAL_PROMPT": "0"}
        g = subprocess.run(["git", "-C", str(top), "worktree", "list", "--porcelain"],
                           capture_output=True, text=True, timeout=10, env=env)
        trees += [Path(l[len("worktree "):]) for l in g.stdout.splitlines() if l.startswith("worktree ")] if g.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        pass
    return tuple(t for n, t in enumerate(trees) if os.path.realpath(t) not in {os.path.realpath(x) for x in trees[:n]})


def scope_paths(name, home=None):
    """[str] — the core's scope_paths(name): per repo of the scope its checkout and every
    `git worktree list` entry, PROJECTS/transcripts/<repo>/, and each login dir's
    projects/<slug>/ for each of those trees, its transcripts and memory both (S2's D1-A,
    2026-10-21). [] for a scope the registry lacks."""
    repos, scopes = _registry()
    if name not in scopes:
        return []
    home = home or Path.home()
    projects = _path_key("projects", Path.home() / "projects")
    logins = _login_dirs(home)
    out, seen = [], set()

    def add(p):
        r = os.path.realpath(p)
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


def _forms(paths):
    """Each path as the prefix test meets it: its real path, its parent's real path joined to its
    own name (a link that is itself the path: `rm` of it), and the real path of a `memory` link in
    it — a login's memory dir linked elsewhere (knowledge-home, a vault) is the scope's wherever it
    points, as it was when scope_paths() named `…/<slug>/memory` itself."""
    out = []
    for p in paths:
        m = os.path.join(p, "memory")
        forms = [os.path.realpath(p), os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))]
        for f in forms + ([os.path.realpath(m)] if os.path.islink(m) else []):
            if f not in out:
                out.append(f)
    return out


def _within(p, dirs):
    r = os.path.realpath(p)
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
    fences.inner = []
    for name in flagged:
        dirs = _forms(scope_paths(name) + _gone_trees(name, repos, scopes))
        # the scratch folders wall the scope but never make a session its own: home is judged on the
        # scope's paths alone, so a cwd in its scratch folder with no project dir is outside (guard-scratch)
        walled = dirs + [d for d in _forms(_scratch(name, repos, scopes)) if d not in dirs]
        sessions = [d for d in dirs if os.path.dirname(d) in logins]   # a login's projects/<slug>, nothing else
        if vendor is not None:
            home = any(_within(([s] + starts[1:])[-1], dirs) and all(_within(x, walled) for x in [s] + starts[1:])
                       for s in vendor)
        else:
            home = (_within(starts[-1], dirs) and all(_within(x, walled) for x in starts)) or \
                bool(transcript and len(starts) > 1 and _within(starts[1], dirs) and _within(transcript, sessions))
        if not dirs or home:
            fences.inner += walled
            continue
        keys = [k.rsplit("/", 1)[-1] for k in _members(scopes[name], repos)]
        # a path behind a shell variable the hook never sees: `$P/<repo>/…`
        literal = re.compile(r"\$\{?\w+\}?/(?:%s)(?:/|$)" % "|".join(map(re.escape, keys))) if keys else None
        out.append((name, Rules(walled, literal, FENCE_CANDIDATE, FENCE_HARMLESS, fence=True)))
    return out


fences.inner = []   # the dirs of the scopes this session is inside: its cwd there is never logged


def _gone_trees(name, repos, scopes):
    """Each login's session folders of a scope's worktrees that are gone (`<slug>--claude-worktrees-<topic>`):
    scope_paths() names only the trees alive now, and a merged worktree's logs outlive it (the core's
    scope_paths() docstring leaves that prefix to the reader; review S2, 2026-10-22)."""
    projects, out = _path_key("projects", Path.home() / "projects"), []
    for key in _members(scopes.get(name), repos):
        if key in repos:
            slug = re.sub(r"[^A-Za-z0-9]", "-", str(projects / key))
            for d in _login_dirs(Path.home()):
                out += sorted(glob.glob(os.path.join(glob.escape(str(d / "projects")), glob.escape(slug) + "--claude-worktrees-*")))
    return out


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
    real = os.path.realpath(projects)
    for key in _members(scopes.get(name), repos):
        if key in repos:
            # git names a worktree by its real path, a session by the folder it started in: a tree under
            # the projects folder's real path is also slugged under the folder as written (a linked one)
            for t in _trees(projects / key):
                forms = [str(t), os.path.realpath(t)]
                forms += [str(projects) + f[len(real):] for f in forms[1:] if f.startswith(real + os.sep)]
                out += [os.path.join(root, re.sub(r"[^A-Za-z0-9]", "-", f)) for f in forms]
            for top in dict.fromkeys((str(projects / key), os.path.realpath(projects / key))):
                slug = re.sub(r"[^A-Za-z0-9]", "-", top)
                out += sorted(glob.glob(os.path.join(glob.escape(root), glob.escape(slug) + "--claude-worktrees-*")))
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


def fence_log(scope, tool, cwd, session):
    """One line in the log dir's fence.log; a log that cannot be written never stops the refusal."""
    try:
        d = _path_key("log-dir", Path.home() / ".local" / "state" / "regatta")
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "fence.log", "a", encoding="utf-8") as f:
            f.write("\t".join((time.strftime("%Y-%m-%dT%H:%M:%S%z"), scope, tool or "", cwd, session or "")) + "\n")
    except OSError:
        pass


# The fence's one door (fence-start-door, 2026-10-31; wharf-runs' bin/door.py is the tools' half): a session
# outside a scope may start a fresh run inside it, write-in only, by exactly these two commands —
#   pickup seed TOPIC --file BRIEF --no-start --repo REPO       dispatch BRANCH --next --repo REPO
# REPO a checkout of the scope's repos, BRIEF outside it, each flag once and nothing else; the tool word bare
# (PATH, no runner) or this checkout's own `modules/wharf-runs/bin/` tool by path, after `bash` or `python3` at most. One simple
# command: no operator, redirection, substitution, variable, glob, comment or second line, so nothing the
# tools print can be piped, saved or re-read here. Never for an unattended caller. The tools judge the same
# door again and, through it, print only a summary (names, counts, the branch) and keep their own words inside
# the node, so the pass here lets the brief flow in and nothing out.
DOOR_SHAPES = {"pickup": ({"--file": True, "--repo": True, "--no-start": False}, re.compile(r"^(?!.*-raw$)[a-z0-9][a-z0-9-]{2,39}$")),
               "dispatch": ({"--repo": True, "--next": False}, re.compile(r"^claude/[A-Za-z0-9._/-]+$"))}
DOOR_RUNNERS = {"pickup": re.compile(r"^python3?(\.[0-9]+)?$"), "dispatch": re.compile(r"^bash$")}
DOOR_BAD = re.compile(r"[\n\r;&|<>()`$*?\[\]{}#!\\]")


def door_tool(word, tool, cwd, runner):
    """WORD runs the real TOOL, which asks bin/door.py first: bare with no runner (PATH's shim), or by path this
    checkout's own wharf-runs tool (the one beside this hook) or the `home` file's. A runner before a bare name
    runs a file of the cwd's, and another folder's copy (an old worktree's, a forged one) has no door."""
    if "/" not in word:
        return not runner
    real = resolve(word, cwd)
    home = module_tool("wharf-runs", tool)   # its bare name when no `home` file names a checkout: never a path then
    own = {os.path.realpath(os.path.join(os.path.dirname(TOOLS), "wharf-runs", "bin", tool))} \
        | ({os.path.realpath(home)} if os.path.isabs(home) else set())
    return os.path.isfile(real) and real in own


def door_ok(cmd, cwd, scope, r):
    """True when CMD is the door's exact shape into SCOPE (module comment above)."""
    if any(os.environ.get(n) for n in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")) or DOOR_BAD.search(cmd):
        return False
    try:
        words = shlex.split(cmd)
    except ValueError:
        return False
    runner = len(words) > 1 and os.path.basename(words[1]) in DOOR_RUNNERS and DOOR_RUNNERS[os.path.basename(words[1])].match(words[0])
    if runner:
        words = words[1:]
    tool = os.path.basename(words[0]) if words else ""
    if tool not in DOOR_SHAPES or not door_tool(words[0], tool, cwd, runner):
        return False
    shape, name_re = DOOR_SHAPES[tool]
    got, pos, rest = {}, [], words[1:]
    i = 0
    while i < len(rest):
        w = rest[i]
        if w.startswith("-"):
            if w not in shape or w in got:
                return False
            if shape[w]:
                if i + 1 >= len(rest) or rest[i + 1].startswith("-"):
                    return False
                got[w], i = rest[i + 1], i + 2
                continue
            got[w] = True
        else:
            pos.append(w)
        i += 1
    if set(got) != set(shape):
        return False
    if tool == "pickup" and not (len(pos) == 2 and pos[0] == "seed" and name_re.match(pos[1])):
        return False
    if tool == "dispatch" and not (len(pos) == 1 and name_re.match(pos[0])):
        return False
    repos, scopes = _registry()
    projects = _path_key("projects", Path.home() / "projects")
    checkouts = {os.path.realpath(projects / k) for k in _members(scopes.get(scope), repos) if k in repos}
    if resolve(got["--repo"], cwd) not in checkouts:
        return False
    return tool != "pickup" or not inside(got["--file"], cwd, r)


def fence(data):
    """The refusal for a call that crosses a confidential scope's fence, or None."""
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
    return list(dict.fromkeys(str(v) for v in vs if v))


def _bulletins(cwd, own):
    """Every `atlas/hooks/bulletin.py` beside TOOLS, in a linked worktree of TOOLS's checkout, or in an ancestor of
    the call's cwd or workspace (`vendor-hooks` wires TOOLS from the main checkout, while a session works in a linked
    worktree whose relative `cd`, glob or `find . -exec` resolves there)."""
    cands = [os.path.join(os.path.dirname(TOOLS), "atlas", "hooks", "bulletin.py")]
    for t in _trees(Path(TOOLS).parent.parent):
        p = os.path.join(str(t), "modules", "atlas", "hooks", "bulletin.py")
        if os.path.lexists(p):
            cands.append(p)
    for r in [cwd, *(own if isinstance(own, list) else [])]:
        if not (isinstance(r, str) and r):
            continue
        e = os.path.abspath(os.path.expanduser(r))
        for base in dict.fromkeys((e, os.path.realpath(e))):
            for d in (Path(base), *Path(base).parents):
                for rel in (("modules", "atlas", "hooks", "bulletin.py"), ("atlas", "hooks", "bulletin.py")):
                    p = os.path.join(str(d), *rel)
                    if os.path.lexists(p):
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
    mine = lambda rl: bool(own) and all(isinstance(w, str) and _within(w, [rl]) for w in own)
    pairs = [(v, os.path.realpath(os.path.expanduser(v))) for v in vs]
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
    names = sorted(n for n in {*map(os.path.basename, reals), *(os.path.basename(os.path.expanduser(v).rstrip(os.sep)) for v in vs)}
                   if n and not os.path.isdir(os.path.join(os.path.dirname(TOOLS), n)))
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


def main():
    data = json.loads(sys.stdin.read())
    if data.get("hook_event_name") != "PreToolUse":
        return
    cwd = data.get("cwd") or os.getcwd()
    tool, inp = data.get("tool_name"), data.get("tool_input") or {}
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        live = os.path.join(os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join("~", ".claude")), "settings.json")
        if path and resolve(path, cwd) == os.path.realpath(live):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": SETTINGS_REASON.format(
                    tool=tool, owner=OWNER, cs=os.path.join(TOOLS, "bin", "claude-settings"))}}, ensure_ascii=False))
            return
        try:
            hooked = bool(path) and resolve(path, cwd, follow=False) in cli_hooks_files()
        except Exception:
            hooked = False
        if hooked:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": CLI_HOOKS_REASON.format(
                    tool=tool, path=path, owner=OWNER, vh=os.path.join(TOOLS, "bin", "vendor-hooks"))}}, ensure_ascii=False))
            return
    if tool == "Bash":   # before the vault lookup: a Mac without Drive mounted is guarded too
        hit = sessionpipe_hit(inp.get("command") or "")
        if hit:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": SESSIONPIPE_REASON.format(what=hit, owner=OWNER, sheep=sheep(),
                                                                      front=FRONT or "its front end")}}, ensure_ascii=False))
            return
    try:   # the fence fails open on its own, so the secrets check below still runs
        why = fence(data)
    except Exception:
        why = None
    if why:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": why}}, ensure_ascii=False))
        return
    def walls():   # each wall built as it is judged: one that cannot be built never costs the ones before it
        dirs = secrets_dirs()
        if dirs:
            yield Rules(dirs, LITERAL, CANDIDATE, HARMLESS), REASON
        r = guarded_rules()
        if r:
            yield r, GUARDED_REASON
        yield cli_logins_rules(), CLI_LOGINS_REASON   # guarded dirs and the CLI logins: with or without Drive
    for r, reason in walls():
        what = touches(tool, inp, cwd, r)
        if what:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": reason.format(what=what, owner=OWNER)}}, ensure_ascii=False))
            return
    why = vault_wall(data)   # last: the walls above keep their time on a large command
    if why:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": why}}, ensure_ascii=False))


def touches(tool, inp, cwd, r):
    """What the call would read or write in the rules' folders, or None."""
    if tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        if inside(path, cwd, r):
            return f"{tool} of {path}"
    elif tool == "Grep":
        path = inp.get("path") or cwd
        if inside(path, cwd, r) or holds(path, cwd, r):
            return f"Grep over {path}"
    elif tool == "Bash":
        return bash_hit(inp.get("command") or "", cwd, r)
    return None


if __name__ == "__main__":
    try:
        main()
    except Exception:   # fail open — see the docstring
        pass
    sys.exit(0)
