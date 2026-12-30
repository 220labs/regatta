#!/usr/bin/env python3
"""The gh gate's policy: what a gh call may run, judged from the words it was started with
(docs/vendor-github-parity-redo-2026-12-21.md, S1 and S2; R2, R3, R6 to R10).

    python3 gh_policy.py snapshot VERSION [REFERENCE] > gh_reference.tsv
        the verb and flag table, from the file REFERENCE, `gh help reference` of gh VERSION, else from the gh on PATH
        (`reference()`: its persistent flags shown, the host's aliases and extensions left out); the generator is
        kept: regenerate the table when gh moves, and look over the rows below for each new verb

Pure: `judge(words, context, load)` takes gh's words (argv after `gh`), a `Context` and, for `gh api`, the caller's
reader of a file or stdin, and gives a `Verdict`, the words to run (with their stdin) or one refusal line; it reads no
shell text, environment, folder or network itself. One table judges every road, attended or not: the roads differ by
their context, never by a list (R2). It fails closed (R3): an unreadable snapshot, an unknown verb (a user's alias, an
extension, a verb newer than the snapshot), an unlisted flag, a flag before the verb path, a short cluster or a glued
short value (`-bx`, `-b=x`), a bool flag given `=` (`--draft=false`) and a flag given twice (but `gh api`'s -f, -F and
-H) each refuse, and on a write a `--jq` that reads gh's environment (the token): what is judged is what gh will read.
A flag's value is the next word whatever it starts with, as gh's flag library reads it; after `--` every word is a
positional. A verb that is a group too (`codespace ports`) takes no positional: gh would read `ports -c x visibility
…` as the verb under it. A refusal is one line and never repeats a flag's value, which a shell may have expanded from
a secret.

The rows (one per verb of gh_reference.tsv: its flags, and the columns below): a verb in neither READS nor HOST_ONLY
is a write (the gate signs a write as the machine account; a HOST_ONLY verb changes this host, or connects to a
codespace, and keeps the host's login); UNATTENDED refuses with its reason in a run nobody watches (the landing verbs,
the account and gh's own config, a browser on the host: D1 B's answer opened the rest; `--web` alike),
UNATTENDED_FLAGS a verb given one of its flags (a repository made public, a tag deleted), and `repo sync` onto a
remote repository or with `--force`; ALWAYS refuses on every road (R13: `repo create`, and `repo fork`), ALWAYS_FLAGS a
verb given one of its flags (`pr close` and `pr merge` with `--delete-branch`); WIDE reads
every repository the token reaches and refuses under a confidential fence; LOCAL touches this host's files or runs git
(with LOCAL_FLAGS and every file-typed flag), refused in remote-only mode (S6, R15). A file a call only reads passes there
where the caller read it itself under the run's roots (`file_words()` says which words name one, `Context.files` holds
those it read); TAKES_BRANCH and TAKES_REPO are the verbs gh completes from the folder, whose words the gate then writes.

`gh api` (R7, R8) is judged as a request and sent as words written here, never the caller's: `route()` decodes the
endpoint into segments and refuses one a server could read another way (a dot segment, `//`, `;`, `#`, a second
encoding, a host but api.github.com), `request()` reads the fields as gh types them (no nested key, no field twice,
{owner} and {repo} filled from the context's repository), and the call goes out as `api --method M <path> --input -`
with its JSON body on stdin, a GET's fields in the query, headers and output flags from closed lists. Unattended, a
REST write passes on the WRITES families alone, with no query string, and GraphQL only when every top-level definition
is a query or a fragment (`graphql_kinds()`; a document it does not read refuses on every road). Under a confidential
fence only `repos/OWNER/NAME/…`, `rate_limit` and `meta` pass, less a timeline, events, forks, an issue's parent,
sub-issues and dependencies and a compare across repositories, no pull request's head from another repository, and
nothing that names a fenced one.

The brake (R9; D1 B's note, docs/todo-parked-2026-12-27.md [run-pr-body]), unattended and in the run's own repository
only (a `-R` naming
another passes): `pr create` and `pr revert` gain `--draft` (a REST body `draft`), and a write any of whose selectors
may be the run's own pull request (none or an empty one, its number, `+` or `#` before it, its URL whatever `-R` says,
or its branch) is refused; a repository that does not read as another one counts as the own; with its number or branch
unknown every such write is refused, and over REST one by a comment's id (a reply to one too), which does not say whose
it is. `label edit|delete` of a hold label, `--remove-label` of one from any pull request, and a REST write that
drops one or replaces or clears a label list are refused there too (automerge.yml lands a ready one without it). A
repository whose plan refuses drafts refuses the create: GitHub's answer is the caller's, never retried as a ready
pull request.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from typing import Callable, NamedTuple
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

from run_gh import CROSS_RE, _slug_hit   # beside this file: the caller puts the folder on sys.path

SNAPSHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gh_reference.tsv")


def _paths(text: str) -> frozenset:
    return frozenset(tuple(p.split()) for p in text.split(";") if p.strip())


# seeded from the held build's READ_VERBS, READ_THIRD and READ_TOP_VERBS (its aliases now resolved by the table)
READS = _paths("""pr view; pr list; pr checks; pr diff; pr status; pr checkout; run view; run list; run watch;
run download; issue view; issue list; issue status; repo view; repo list; repo clone; repo gitignore list;
repo gitignore view; repo license list; repo license view; repo set-default; repo deploy-key list; repo autolink list;
repo autolink view; release view; release list; release download; release verify; release verify-asset;
workflow view; workflow list; label list; cache list; secret list; variable list; variable get; project view;
project list; project field-list; project item-list; gist view; gist list; gist clone; codespace list; codespace view;
auth status; auth token; config get; config list; alias list; extension list;
extension search; extension browse; ssh-key list; gpg-key list; ruleset list; ruleset view; ruleset check; org list;
attestation verify; attestation download; attestation trusted-root; agent-task list; agent-task view;
search code; search commits; search issues; search prs; search repos; status; browse; completion; licenses;
discussion list; discussion view; preview prompter; repo read-dir; repo read-file; issue artifact list;
issue artifact view; issue artifact download; event subscription list; event subscription view; skill list;
skill search; skill preview""")
# no GitHub write, under the host's login: gh stores no login while a GH_TOKEN is set, and connects to a codespace
# `codespace list` showed under it. Not `extension exec`: an extension may write anything
HOST_ONLY = _paths("""auth; alias; config; extension install; extension remove; extension upgrade; extension create;
codespace ssh; codespace cp; codespace code; codespace jupyter; codespace logs; codespace ports;
codespace ports forward; skill install; skill update""")
LANDING = "a landing verb: the run's pull request lands through /finish"
ACCOUNT = "the account's login, keys or gh's own config"
DRAFTS = _paths("pr create; pr revert")   # each opens a pull request
UNATTENDED = {**dict.fromkeys(_paths("pr merge; pr ready; pr update-branch"), LANDING),
              ("repo", "delete"): "a repository deleted",
              **dict.fromkeys(_paths("auth; alias; extension; config; ssh-key; gpg-key"), ACCOUNT),
              **dict.fromkeys(_paths("browse; codespace code; codespace jupyter"),
                              "it opens a browser or an editor on this host"),
              **dict.fromkeys(_paths("codespace ssh; codespace cp; codespace logs; codespace ports; "
                                     "codespace ports forward"),
                              "it connects into a codespace of the host's login, starting a stopped one"),
              ("copilot",): "it downloads and runs the Copilot CLI",
              ("skill",): "it installs or changes agent skills on this host"}
# what D1 B kept closed by flag (the 2026-12-18 doc: no repository made public, no remote branch or tag deleted, no
# branch moved)
UNATTENDED_FLAGS = {("repo", "edit"): (("visibility", "default-branch"), "a repository's visibility or default branch"),
                    ("release", "delete"): (("cleanup-tag",), "a tag deleted")}
ALWAYS = {("repo", "create"): "create it with modules/wharf/bin/github-repo <path>: the machine account creates it, "
                              "the owner is made admin and offered the transfer (R13)",
          ("repo", "fork"): "a fork is a new repository the owner is not made admin of: the machine account's new "
                            "repositories go through modules/wharf/bin/github-repo (D1 B)"}
# and by flag: `pr close -d` deletes the head of a pull request that did not merge, `pr merge -d` the local branch too
# (docs/pr-rerun-close-2026-12-14.md, D1-C; checkpoint's gh_deletion denies what a command's words show)
ALWAYS_FLAGS = dict.fromkeys(_paths("pr close; pr merge"), (
    ("delete-branch",), "no agent deletes a branch (the owner's D1, 2026-09-25); run it without -d or --delete-branch"))
HOLD_LABELS = ("hold", "lander-hold")   # automerge.yml holds a pull request while it carries one
# flags a leaf command declares persistent, which `gh help reference` never prints (gh 2.108.0's own examples use them)
UNPRINTED = {path: {"repo": ("R", "v")} for path in ("browse", "repo rename", "repo read-file", "repo read-dir",
                                                     "agent-task create", "agent-task view")}
WIDE = _paths("""search; status; repo list; org list; gist; project; agent-task; codespace; copilot; skill search;
extension search; extension browse; extension exec; event""")
# remote-safe: the held build's bypass list (`_plain_gh_bypass_ok`) less `release verify-asset`, whose positional is a
# file; every other verb is LOCAL
REMOTE_SAFE = _paths("""api; status; pr view; pr list; pr status; pr checks; pr diff; pr create; pr edit;
pr comment; pr close; pr reopen; pr review; pr update-branch; issue view; issue list; issue status; issue create;
issue edit; issue comment; issue close; issue reopen; issue pin; issue unpin; issue lock; issue unlock;
issue transfer; issue delete; repo view; repo list; repo create; repo edit; repo archive; repo unarchive;
repo delete; repo gitignore; repo license; repo autolink; release view; release list; release create; release edit;
release delete; release delete-asset; release verify; run view; run list; run watch; run rerun; run cancel;
run delete; workflow view; workflow list; workflow run; workflow enable; workflow disable; label list; label create;
label edit; label delete; cache list; cache delete; gist view; gist list; gist delete; gist rename; project; search;
ruleset; variable list; variable get; variable set; variable delete; repo read-dir; repo read-file""")
LOCAL_FLAGS = frozenset(("output", "dir", "clobber", "clone", "web", "source", "push", "remote", "delete-branch",
                         "editor", "worktree", "recurse-submodules", "env-file", "body-file", "notes-file",
                         "recover", "fill", "fill-first", "fill-verbose", "notes-from-tag", "cleanup-tag"))
FILE_READS = ("attach", "body-file", "env-file", "notes-file", "template")   # file flags gh only reads; `-` is stdin
# the REMOTE_SAFE verbs whose selector gh takes from the checked-out branch where none is given (the reference's
# `[… | <branch>]`), and those whose repository it takes from the folder whatever GH_REPO says
TAKES_BRANCH = _paths("""pr view; pr checks; pr diff; pr comment; pr edit; pr review; pr update-branch;
ruleset check""")
TAKES_REPO = _paths("repo view; repo edit; repo archive; repo unarchive; repo delete")
BRAKE = _paths("""pr edit; pr comment; pr close; pr reopen; pr review; pr lock; pr unlock; issue comment; issue edit;
issue close; issue reopen; issue lock; issue unlock; issue pin; issue unpin; issue transfer; issue delete""")

# `gh api`: the REST writes of a repository an unattended run may send, after repos/OWNER/NAME (N a number, * a name)
WRITES = {method: tuple(tuple(p.strip().split("/")) for p in paths.split(";")) for method, paths in {
    "POST": "issues; issues/N/comments; issues/N/labels; issues/N/assignees; labels; milestones; pulls; "
            "pulls/N/comments; pulls/N/comments/N/replies; pulls/N/reviews; pulls/N/reviews/N/events; "
            "pulls/N/requested_reviewers",
    "PATCH": "issues/N; issues/comments/N; milestones/N; pulls/N; pulls/comments/N",
    "PUT": "issues/N/labels; issues/N/lock; pulls/N/reviews/N; pulls/N/reviews/N/dismissals",
    "DELETE": "issues/N/labels; issues/N/labels/*; issues/N/assignees; issues/N/lock; issues/comments/N; milestones/N; "
              "pulls/N/requested_reviewers; pulls/N/reviews/N; pulls/comments/N"}.items()}
OFF_WRITES = ("unattended, a REST write passes only on the families of gh_policy.WRITES (a repository's issues, pulls, "
              "their comments, labels and reviews, a new label, milestones); a merge, update-branch, review threads, "
              "deployments, statuses, collaborators and everything else stay out")
HEADERS = ("accept", "x-github-api-version", "if-none-match", "if-modified-since")   # never a method override
API_FLAGS = ("allow-escape-sequences", "cache", "include", "jq", "paginate", "preview", "silent", "slurp", "template",
             "verbose")   # what shapes gh's output: handed on as given
# what shows or takes another repository, on the decoded path after OWNER/NAME: an issue's kin, and a compare's
# `OWNER:`, which CROSS_RE misses past a `#` or `?` of a branch's name
KIN_RE = re.compile(r"^issues/[^/]+/(?:parent|sub_issues?|dependencies)(?:/|$)|(?:^|/)compare/.*:", re.I)
FENCE_ROOTS = (["rate_limit"], ["meta"])   # beside repos/OWNER/NAME: they show no repository


class Context(NamedTuple):
    """What the gate knows of the call (S13 fills it from the run's record). The default is the strictest context S9
    gives (unattended, fenced, nothing known); remote_only is a road's mode, which S6 sets."""
    unattended: bool = True
    fenced: bool = True          # some confidential scope the run is outside
    remote_only: bool = False    # outside a vendor's sandbox, in an empty folder (S6)
    own_repo: str = ""           # the run's own repository, OWNER/NAME; "" when unknown
    repo: str = ""               # the repository a call naming none reaches (GH_REPO, else the folder's remote)
    branch: str = ""             # the run's branch
    own_pr: "int | None" = None  # the run's own pull request's number; 0 none; None unknown
    files: frozenset = frozenset()   # remote-only: the file names the caller read itself, under the run's roots
    slugs: "frozenset | None" = None   # the fenced repositories (gh_fence's), read where fenced; None unknown


class Verdict(NamedTuple):
    words: "list | None"         # the words to run, None when refused
    why: str                     # the refusal line, "" when it runs
    write: bool = False
    stdin: "bytes | None" = None   # `gh api`'s body, for the `--input -` of the words; None: hand on the caller's
    reached: tuple = ()          # the repositories an unattended write may go to by name, as owner/name in lower case


class Refusal(Exception):
    """Why a `gh api` call refuses: one line that repeats no value."""


HEAD_RE = re.compile(r"^#{2,4} gh ([a-z][a-z0-9-]*(?: [a-z][a-z0-9-]*)*)(.*)$")
FLAG_RE = re.compile(r"^ +(?:-([A-Za-z0-9]), )?--([a-z0-9][a-z0-9-]*)(\[=true\|false\])?(?: (\S+))?")


def snapshot(text: str, version: str) -> str:
    """gh_reference.tsv's text from `gh help reference`: a `verb` line per leaf command with every flag it reads (its
    groups' included), `long,short,kind` (b bool, v a value, f a file or folder, o a value given only with `=`), and
    an `alias` line per alias with what it stands for. A group that runs on its own (`codespace ports [flags]`: flags
    beyond `--help`, no `<command>`) has a row of its own, and its output flags (gh's JSON flags, set on the command
    alone) are never its children's."""
    flags, parent, runs, aliases, in_alias, cur = {}, {}, {}, {}, False, None
    for line in text.splitlines():
        m = HEAD_RE.match(line)
        if m:
            cur, in_alias = m.group(1), False
            flags[cur] = dict(UNPRINTED.get(cur, {}))
            runs[cur] = not re.search(r"<command>|\[subcommand\]", m.group(2))
            parent[cur] = cur.rsplit(" ", 1)[0] if " " in cur else None
            continue
        if cur is None:
            continue
        if line == "Aliases":
            in_alias = True
        elif in_alias and line.startswith("gh "):
            for a in line.split(","):
                aliases[a.strip()[3:]] = cur
        elif line.startswith('Alias for "'):
            flags.pop(cur)   # an alias from gh's config (`co`, a user's), never a built-in: unknown to the table
            cur = None
        else:
            f = FLAG_RE.match(line)
            if f:
                short, long, boolean, typ = f.groups()
                kind = "b" if boolean else "o" if (typ or "").startswith("string[=") \
                    else "f" if typ in ("file", "path", "directory") else "v"
                flags[cur][long] = (short or "", kind)
    groups = {p for p in parent.values() if p}
    runs = {p: runs[p] and set(flags.get(p, {})) - {"help"} != set() for p in runs}
    parent = {k: v for k, v in parent.items() if k in flags}
    out = [f"# gh {version}'s `gh help reference`, by gh_policy.py snapshot: kind b bool, v value, f a file or folder, "
           "o a value only with `=`"]
    for path in sorted(p for p in flags if p not in groups or runs[p]):
        own, p = {"help": ("", "b"), **flags[path]}, parent.get(path)   # cobra's --help, on every command
        while p:
            own = {**{k: v for k, v in flags[p].items() if not runs[p] or k not in ("json", "jq", "template")}, **own}
            p = parent.get(p)
        out.append("verb\t%s\t%s" % (path, " ".join(f"{k},{s},{kd}" for k, (s, kd) in sorted(own.items()))))
    out += ["alias\t%s\t%s" % (a, t) for a, t in sorted(aliases.items())]
    return "\n".join(out) + "\n"


def reference(gh: str = "gh") -> str:
    """`gh help reference` of the gh at GH under an empty scratch home and config whose aliases point into every
    group: gh prints a group's persistent flags (`-R`, `--help`) only for a group an alias points into, and the
    host's own aliases and extensions stay out."""
    with tempfile.TemporaryDirectory() as t:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GH_", "GITHUB_", "XDG_"))}
        env.update(HOME=t, GH_CONFIG_DIR=os.path.join(t, "gh"), XDG_CONFIG_HOME=t, XDG_DATA_HOME=t,
                   XDG_STATE_HOME=t, XDG_CACHE_HOME=t, GH_NO_UPDATE_NOTIFIER="1", GH_PROMPT_DISABLED="1")
        os.mkdir(env["GH_CONFIG_DIR"])

        def run() -> str:
            return subprocess.run([gh, "help", "reference"], capture_output=True, text=True, timeout=120, env=env,
                                  stdin=subprocess.DEVNULL, check=True).stdout
        heads = [m.group(1) for m in map(HEAD_RE.match, run().splitlines()) if m]
        groups = sorted({h.rsplit(" ", 1)[0] for h in heads if " " in h})
        with open(os.path.join(env["GH_CONFIG_DIR"], "config.yml"), "w", encoding="utf-8") as f:
            f.write("aliases:\n" + "".join("    zzgate%d: %s\n" % (i, next(h for h in heads if h.startswith(g + " ")))
                                           for i, g in enumerate(groups)))
        return run()


def load(path: "str | None" = None) -> tuple:
    """({verb path: {long: (short, kind)}}, {alias path: path}) from the snapshot; raises ValueError on a torn line."""
    verbs, aliases, path = {}, {}, path or SNAPSHOT
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            kind, name, rest = line.rstrip("\n").split("\t")
            if kind == "verb":
                flags = {long: (short, kd) for long, short, kd in (x.split(",") for x in rest.split())}
                if not {kd for _, kd in flags.values()} <= set("bvfo"):
                    raise ValueError(f"{path}: {name}: a flag of an unknown kind")
                verbs[tuple(name.split())] = flags
            elif kind == "alias":
                aliases[tuple(name.split())] = tuple(rest.split())
            else:
                raise ValueError(f"{path}: an unknown line kind {kind!r}")
    if not verbs:
        raise ValueError(f"{path}: no verbs")
    return verbs, aliases


_TABLE = None


def table() -> "tuple | None":
    global _TABLE
    if _TABLE is None:
        try:
            _TABLE = load()
        except (OSError, ValueError, UnicodeDecodeError) as e:
            sys.stderr.write(f"gh_policy: the table does not read: {e}\n")
            return None
    return _TABLE


def expand(path: tuple, aliases: dict) -> tuple:
    """PATH with gh's built-in aliases resolved (`cs ls` is `codespace list`)."""
    for _ in range(3):
        for k in range(len(path), 0, -1):
            if path[:k] in aliases:
                path = aliases[path[:k]] + path[k:]
                break
        else:
            break
    return path


def verb(args: list, verbs: dict, aliases: dict) -> "tuple | None":
    """(the verb's path, how many words it took) when ARGS start with a verb's words, else None."""
    head = []
    for w in args[:3]:
        if w.startswith("-"):
            break
        head.append(w)
    for n in range(len(head), 0, -1):
        path = expand(tuple(head[:n]), aliases)
        if path in verbs:
            return path, n
    return None


def _row(path: tuple, col: "frozenset | dict", verbs: dict) -> "tuple | None":
    """The longest start of PATH that COL lists, else None. A group stands for every verb under it, but one that is a
    verb too (`codespace ports`) for itself alone."""
    return next((path[:k] for k in range(len(path), 0, -1)
                 if path[:k] in col and (k == len(path) or path[:k] not in verbs)), None)


def _shown(word: str) -> str:
    """WORD for a refusal line: printable ASCII, clipped."""
    return re.sub(r"[^ -~]", "?", word)[:40]


def read(rest: list, flags: dict, many: tuple = (), spots: "dict | None" = None) -> "tuple | str":
    """({long: value, or True for a bool or a bare optional}, positionals) as gh reads REST, or why it refuses. A flag
    of MANY may be given again, and gives the list of its values. SPOTS gains where each value stands, {long: [(the word's
    index in REST, where in it the value starts)]}, the positionals under ""."""
    shorts = {s: long for long, (s, _) in flags.items() if s}
    given, pos, i = {}, [], 0
    spots = {} if spots is None else spots
    while i < len(rest):
        w = rest[i]
        i += 1
        if w == "--":
            pos += rest[i:]
            spots.setdefault("", []).extend((k, 0) for k in range(i, len(rest)))
            break
        if w.startswith("--"):
            long, eq, val = w[2:].partition("=")
        elif w.startswith("-") and w != "-":
            if len(w) != 2:
                return f"{_shown(w[:2])}…: a cluster or a glued short value: give each flag apart, its value " \
                       "the next word"
            long, eq, val = shorts.get(w[1], w), "", ""
        else:
            pos.append(w)
            spots.setdefault("", []).append((i - 1, 0))
            continue
        if long not in flags:
            # never the word itself: a value may be glued to it (`--body"$X"`) or quoted into it
            known = max((f for f in flags if w.startswith("--" + f)), key=len, default="")
            at = f"--{known}…" if known else w if re.fullmatch("-[A-Za-z0-9]", w) else f"word {i} after the verb"
            return f"{at}: not a flag of this verb in the gate's table (a value is the next word, or after =)"
        if long in given and long not in many:
            return f"--{long}: given twice"
        kind = flags[long][1]
        if kind == "b" and eq:
            return f"--{long}=…: a bool flag is given bare"
        if kind in ("b", "o"):
            val = val if eq else True
        elif not eq and i < len(rest):
            val, i = rest[i], i + 1
        elif not eq:
            return f"--{long}: no value"
        if val is not True:
            spots.setdefault(long, []).append((i - 1, len(w) - len(val) if eq else 0))
        given[long] = given.get(long, []) + [val] if long in many else val
    return given, pos


def file_words(words: list) -> list:
    """[(the word's index, where the name starts in it, where it ends)] of each file of this host the call WORDS only
    reads: a FILE_READS flag's, a `-F key=@file`'s, `gh api --input`'s, and those `release create` uploads (these and
    an --attach less their `#label`). Stdin is none; [] where the words do not read, which judge() says."""
    verbs, aliases = table()
    path, n = verb(words, verbs, aliases) or ((), 0)
    spots, api = {}, path == ("api",)
    if not path or isinstance(read(words[n:], verbs[path], ("raw-field", "field", "header") if api else (), spots), str):
        return []
    found = [(i, at, len(words[n + i]) if f != "attach" else at + len(words[n + i][at:].partition("#")[0]))
             for f in (("input",) if api else FILE_READS) for i, at in spots.get(f, ())
             if f != "template" or verbs[path][f][1] == "f"]   # mostly an output format; the others name a file under any kind
    if api or path == ("workflow", "run"):
        for i, at in spots.get("field", ()):
            key, eq, val = words[n + i][at:].partition("=")
            found += [(i, at + len(key) + 2, len(words[n + i]))] if eq and val.startswith("@") else []
    if path == ("release", "create"):
        found += [(i, 0, len(words[n + i].partition("#")[0])) for i, _ in spots.get("", ())[1:]]
    return [(n + i, at, end) for i, at, end in found if words[n + i][at:end] != "-"]


def _slug(text: str) -> str:
    parts = [p for p in text.lower().split("/") if p]
    return "/".join(parts[-2:]).removesuffix(".git") if len(parts) >= 2 else ""


PLAIN_RE = re.compile(r"(?:[A-Za-z0-9_.-]+/)?[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")   # [HOST/]OWNER/NAME


def _repo_path(repo: str) -> str:
    """REPO as [HOST/]OWNER/NAME, a URL or `git@host:o/r` by its decoded path, as gh reads it; "" where it does not
    reduce to one."""
    if re.match(r"git@|(?:git\+)?(?:https?|ssh):|git:", repo):
        try:
            u = urlsplit("ssh://" + repo.replace(":", "/", 1) if repo.startswith("git@") else repo)
        except ValueError:
            return ""
        repo = unquote(u.path).strip("/")
    return repo if PLAIN_RE.fullmatch(repo) else ""


def _own_repo(repo: str, ctx: Context) -> bool:
    """True when REPO (a `-R` value or the context's) may be the run's own repository: one that does not reduce to
    OWNER/NAME may be it."""
    path = _repo_path(repo)
    return not ctx.own_repo or not path or _slug(path) == _slug(ctx.own_repo)


PATH_RE = re.compile(r"/([^/]+)/([^/]+)/(?:pull|issues)/([0-9]+)")   # gh's, on a URL's decoded path; ASCII digits


def _url(target: str) -> "tuple | None":
    """(OWNER/NAME, the number's digits) of a URL selector as gh reads it (its path decoded, no host needed:
    `https:/o/r/pull/7`), ("", "") for a URL or a percent-encoded word it does not read, None for a word that is no
    URL."""
    if "://" not in target and "%" not in target and not re.match(r"https?:", target, re.I):
        return None
    try:
        u = urlsplit(target)
    except ValueError:
        return "", ""
    m = PATH_RE.match(unquote(u.path)) if u.scheme.lower() in ("http", "https") else None
    return (_slug(m.group(1) + "/" + m.group(2)), m.group(3)) if m else ("", "")


def _is_own_pr(digits: str, ctx: Context) -> bool:
    return ctx.own_pr is None or digits.lstrip("0") == str(ctx.own_pr)   # no int(): gh's digits are unbounded


def _reaches_own(target: str, ctx: Context, own: bool) -> bool:
    """True when a call on TARGET may reach the run's own repository: a URL's own repository overrides `-R` and the
    context (OWN), and one unread may be it."""
    u = _url(target)
    return own if u is None else not u[1] or not ctx.own_repo or u[0] == _slug(ctx.own_repo)


def names_own(target: str, ctx: Context, own: bool) -> bool:
    """True when TARGET (a selector) may be the run's own pull request; OWN, whether the call reaches the run's own
    repository by `-R` or its context, which a URL's own repository overrides, as gh reads it."""
    u = _url(target)
    if u is not None:   # a URL unread may be it
        return not u[1] or _reaches_own(target, ctx, own) and _is_own_pr(u[1], ctx)
    if not own:
        return False
    if not target:   # `"$PR"` unset: gh takes the checked-out branch's
        return True
    m = re.fullmatch(r"#?\+?([0-9]+)", target)   # Go's Atoi takes a leading +
    if m:
        return _is_own_pr(m.group(1), ctx)
    return ctx.own_pr is None or not ctx.branch or target == ctx.branch or target.endswith(":" + ctx.branch)


def _holds(value: object) -> bool:
    """True when a `--remove-label` VALUE, a CSV list to gh, names a hold label."""
    return isinstance(value, str) and any(x.strip().lower() in HOLD_LABELS for x in re.split(r'[,"\r\n]', value))


FILL_RE = re.compile(r":(owner|repo|branch)\b|\{(owner|repo|branch)\}", re.ASCII)   # gh's placeholderRE, what it fills


def _filled(text: str, ctx: Context) -> str:
    """TEXT with gh's placeholders filled, as gh fills an endpoint and a `-F` value: the owner and the name of CTX's
    repository, never the branch, which the context does not know as the folder's."""
    names = {m.group(1) or m.group(2) for m in FILL_RE.finditer(text)}
    parts = _repo_path(ctx.repo).split("/")[-2:]
    if "branch" in names or names and len(parts) < 2:
        raise Refusal("a {branch} placeholder, or {owner} and {repo} where no repository is known: write the name (in "
                      "a text, -f sends it as it stands)")
    return FILL_RE.sub(lambda m: parts[0] if "owner" in m.group() else parts[1].removesuffix(".git"), text)


def route(endpoint: str, ctx: Context) -> tuple:
    """(the path's segments decoded, the query's pairs) of ENDPOINT; refuses one the server could route otherwise."""
    m = re.match(r"https?://([^/?#]*)", endpoint, re.I)
    if m and m.group(1).lower() != "api.github.com":
        raise Refusal("a URL outside api.github.com")
    path, _, query = _filled(endpoint[m.end() if m else 0:], ctx).partition("?")
    if "#" in path + query:
        raise Refusal("a # in the endpoint (write %23)")
    try:
        segs = [unquote(s, errors="strict") for s in path.removeprefix("/").removesuffix("/").split("/")]
        pairs = parse_qsl(query, keep_blank_values=True, errors="strict")
    except ValueError:
        raise Refusal("the endpoint does not decode as UTF-8") from None
    for s in segs:   # a decoded slash stays one segment's (a label `area/ci`), its parts judged alike
        if re.search(r"[\x00-\x1f\x7f;\\]|%[0-9A-Fa-f]{2}", s) or not all(x.strip(" .") for x in s.split("/")):
            raise Refusal("an endpoint with an empty or a dot segment, a `;`, a backslash or a doubly encoded one")
    if not re.fullmatch(r"[a-z][a-z_-]*", segs[0]):
        raise Refusal("the endpoint does not start with a path such as repos/OWNER/NAME")
    return segs, pairs


def _path(segs: list) -> str:
    """SEGS as the path gh sends, `:` and `{` encoded, so gh finds no placeholder left to fill (`me:repo`)."""
    return "/".join(quote(s, safe="!$&'()*+,=@~") for s in segs)


def _text(name: str, ctx: Context, load: "Callable | None") -> str:
    """The text of the file a flag names (`-` stdin), read by the caller's LOAD."""
    if ctx.remote_only and name != "-" and name not in ctx.files:
        raise Refusal("a file outside the run's own folder (remote-only)")
    if load is None:
        raise Refusal("a file or stdin, which this caller does not read for it")
    try:
        return load(name).decode("utf-8")
    except (OSError, ValueError):
        raise Refusal("a file it names does not read as UTF-8 text") from None


def _typed(val: str, ctx: Context, load: "Callable | None") -> object:
    """A `-F` value as gh types it (its magicFieldValue)."""
    if val.startswith("@"):
        return _text(val[1:], ctx, load)
    m = re.fullmatch(r"([+-]?)0*([0-9]{1,19})", val)   # the zeros apart: int() bounds its digits, gh's Atoi does not
    if m and -2 ** 63 <= int(m.group(1) + m.group(2)) < 2 ** 63:
        return int(m.group(1) + m.group(2))
    words = {"true": True, "false": False, "null": None}
    return words[val] if val in words else _filled(val, ctx)


def _no_constant(name: str) -> None:
    raise ValueError(name)   # NaN and Infinity, which json reads and JSON has not


class Request(NamedTuple):
    method: str
    segs: list
    query: list
    body: "dict | list | None"


def request(given: dict, pos: list, ctx: Context, load: "Callable | None") -> Request:
    """The request `gh api` makes of its flags and positionals."""
    if len(pos) != 1:
        raise Refusal("one endpoint, and no other argument")
    if given.get("hostname", "github.com").lower() != "github.com":
        raise Refusal("--hostname: only github.com")
    segs, query = route(pos[0], ctx)
    fields = {}
    for long in ("raw-field", "field"):
        for f in given.get(long, []):
            key, eq, val = f.partition("=")
            if "[" in key or "]" in key:
                raise Refusal(f"--{long}: a nested key (`key[…]`): send the whole JSON body with --input <file> or - (a "
                              "GET's, in the endpoint's query: `?key[]=x`)")
            if not eq or not key or key in fields:
                raise Refusal(f"--{long}: a field is key=value, each key once")
            fields[key] = _typed(val, ctx, load) if long == "field" else val
    method = given.get("method", "POST" if fields or "input" in given else "GET").upper()
    if method not in ("GET", "HEAD", *WRITES):
        raise Refusal("--method: GET, HEAD, POST, PUT, PATCH or DELETE")
    if "input" in given:
        if fields or method in ("GET", "HEAD"):
            raise Refusal("--input beside a field or on a GET: the body holds every field")
        try:
            body = json.loads(_text(given["input"], ctx, load), parse_constant=_no_constant)
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, (dict, list)):
            raise Refusal("--input: the body does not read as a JSON object or list")
        return Request(method, segs, query, body)
    if method in ("GET", "HEAD"):
        shown = {True: "true", False: "false", None: ""}
        return Request(method, segs, query + [(k, v if isinstance(v, str) else str(v) if type(v) is int else shown[v])
                                              for k, v in fields.items()], None)
    return Request(method, segs, query, fields or None)


# one token of a GraphQL document, group 1 empty for a blank, a comment or a string. A block string that holds a
# backslash or ends in a fourth quote is no token: lexers differ on where it ends
GQL_RE = re.compile(r'[ \t\n,]+|#[^\n]*|"""[^\\"]*(?:"{1,2}[^\\"]+)*"""(?!")|"(?!"")(?:\\.|[^"\\\n])*"'
                    r'|(\.\.\.|[!$&():=@\[\]{|}]|[A-Za-z_][A-Za-z0-9_]*|-?[0-9][0-9.eE+-]*)')
GQL_CLOSE = {"(": ")", "[": "]", "{": "}"}


def graphql_kinds(text: str) -> "list | None":
    """The kind of each top-level definition of a GraphQL document (`{…}` alone is a `query`), None for one that does
    not read. TEXT holds no carriage return and no other control character: a server may end a comment at one."""
    if re.search("[\x00-\x08\x0b-\x1f\x7f\x85\u2028\u2029]", text):
        return None
    kinds, closing, at_start, i = [], [], True, 0
    while i < len(text):
        m = GQL_RE.match(text, i)
        if not m:
            return None
        i, tok = m.end(), m.group(1)
        if not tok:
            continue
        if at_start:
            if tok != "{" and not re.match("[A-Za-z_]", tok):
                return None
            kinds.append("query" if tok == "{" else tok)
            at_start = False
        if tok in GQL_CLOSE:
            closing.append(GQL_CLOSE[tok])
        elif tok in (")", "]", "}"):
            if not closing or closing.pop() != tok:
                return None
            at_start = tok == "}" and not closing
    return kinds if kinds and at_start else None


def _graphql(req: Request, given: dict, ctx: Context) -> tuple:
    """(the request with its document judged, whether it writes) of a call to the GraphQL endpoint."""
    if req.method != "POST" or req.query or not isinstance(req.body, dict):
        raise Refusal("graphql is a POST of a query, with no query string")
    if "paginate" in given:
        raise Refusal("graphql --paginate: gh takes it with no body on stdin; ask page by page, `after: $endCursor` "
                      "from the last page's pageInfo")
    body = req.body
    if "input" not in given:   # as gh groups its fields
        top = {k: v for k, v in body.items() if k in ("query", "operationName")}
        rest = {k: v for k, v in body.items() if k not in top}
        body = {**top, "variables": rest} if rest else top
    text = body.get("query")
    if not isinstance(text, str) or set(body) - {"query", "operationName", "variables"}:
        raise Refusal("graphql: a body of query, variables and operationName, the query a text")
    text = text.replace("\r\n", "\n")
    kinds = graphql_kinds(text)
    if kinds is None:
        raise Refusal("graphql: the document does not read (a control character, a block string with a backslash, "
                      "brackets that do not match, or no definition)")
    write = not set(kinds) <= {"query", "fragment"}
    if ctx.unattended and write:
        raise Refusal("unattended, GraphQL passes only as queries and fragments, never a mutation (what only one does, "
                      f"resolving a review thread among it, stays out); over REST, {OFF_WRITES}")
    return req._replace(body={**body, "query": text}), write


def _braked(req: Request, ctx: Context) -> Request:
    """REQ as an unattended run may send it: a write of WRITES, and in the run's own repository the brake (R9)."""
    tail = tuple(req.segs[3:])
    if not _named(req.segs) or not any(len(tail) == len(p) and all(
            re.fullmatch("[1-9][0-9]*", s) if w == "N" else w in ("*", s) for s, w in zip(tail, p))
            for p in WRITES[req.method]):
        raise Refusal(OFF_WRITES)
    if req.query:
        raise Refusal("unattended: a write with a query string: put its fields in the body")
    if not _own_repo("/".join(req.segs[1:3]), ctx):
        return req
    body = req.body if isinstance(req.body, dict) else {}
    if tail == ("pulls",):
        if req.body != body or body.get("draft", True) is not True:
            raise Refusal("a pull request in the run's own repository opens as a draft (`-F draft=true`, or no draft "
                          "field)")
        return req._replace(body={**body, "draft": True})
    if isinstance(req.body, list) and tail[2:3] != ("labels",):
        raise Refusal("a JSON list as the body: only a label list is one")
    replies = tail[0] == "pulls" and tail[2:3] == ("comments",) and (tail[-1] == "replies" or "in_reply_to" in body)
    if ctx.own_pr != 0 and (tail[1:2] == ("comments",) or replies):
        raise Refusal("a comment's id does not say whose it is, and it may be on the run's own pull request "
                      "(docs/todo-parked-2026-12-27.md [run-pr-body])")
    if tail[0] in ("issues", "pulls") and tail[1:2] and tail[1] != "comments" and _is_own_pr(tail[1], ctx):
        raise Refusal("it would write the run's own pull request (its body, title, comments and state are /finish's; "
                      "docs/todo-parked-2026-12-27.md [run-pr-body])")
    drops = "labels" in body if req.method == "PATCH" else req.method != "POST" and tail[2:] == ("labels",)
    if drops or tail[2:3] == ("labels",) and tail[-1].strip().lower() in HOLD_LABELS:
        raise Refusal("a hold label keeps a pull request of this repository from landing (automerge.yml), and a list "
                      "replaced or cleared may drop one: add labels with POST, take another off by its name")
    return req


def _named(segs: list) -> bool:
    """True when SEGS start with repos/OWNER/NAME, plainly written."""
    return segs[0] == "repos" and len(segs) > 2 and all(re.fullmatch(r"[A-Za-z0-9_.-]+", s) for s in segs[1:3])


JQ_ENV = "--jq: it names `env` or `$ENV`, gh's environment, which holds a write's token (filter in a later command)"


def _reads_env(given: dict) -> bool:
    """True when `--jq` may print gh's environment: gh hands it to jq whole, as `env` and `$ENV`
    (`.env` is a field)."""
    return bool(re.search(r"(?<!\.)\benv\b|\$ENV", str(given.get("jq", ""))))


def judge_api(rest: list, flags: dict, ctx: Context, load: "Callable | None") -> Verdict:
    """The verdict on `gh api` with REST: the request judged, and written out again."""
    try:
        "".join(rest).encode("utf-8")
    except UnicodeEncodeError:
        raise Refusal("a word that is not UTF-8") from None
    got = read(rest, flags, ("raw-field", "field", "header"))
    if isinstance(got, str):
        raise Refusal(got)
    given, pos = got
    if "help" in given:
        raise Refusal("--help: ask `gh help api`")
    req = request(given, pos, ctx, load)
    write = req.method not in ("GET", "HEAD")
    if req.segs == ["graphql"]:
        req, write = _graphql(req, given, ctx)
    elif ctx.unattended and write:
        req = _braked(req, ctx)
    if ctx.remote_only and "cache" in given:
        raise Refusal("--cache touches this host's files (remote-only)")
    out = ["api", "--method", req.method, _path(req.segs) + ("?" + urlencode(req.query) if req.query else "")]
    for h in given.get("header", []):
        name, _, val = (x.strip() for x in h.partition(":"))
        if name.lower() == "content-type" and re.fullmatch("application/json *(;.*)?", val, re.I):
            continue   # what the body goes as
        if name.lower() not in HEADERS or not re.fullmatch("[ -~]+", val):
            raise Refusal("--header: one of %s, each with its value" % ", ".join(HEADERS))
        out += ["--header", f"{name}: {val}"]
    if write and _reads_env(given):
        raise Refusal(JQ_ENV)
    for long in API_FLAGS:
        if long in given:
            out += [f"--{long}"] + ([] if given[long] is True else [given[long]])
    stdin = None
    if req.body is not None:
        try:
            stdin = json.dumps(req.body, allow_nan=False).encode("ascii")
        except (ValueError, RecursionError):
            raise Refusal("the body does not write as JSON") from None
        out += ["--header", "Content-Type: application/json", "--input", "-"]
    if ctx.fenced:
        tail = req.segs[3:]
        submits = write and len(tail) == 5 and tail[::2] == ["pulls", "reviews", "events"]   # a review, no feed
        across = CROSS_RE.search("/".join(req.segs)) and not submits or KIN_RE.search("/".join(tail))
        if req.segs not in FENCE_ROOTS and (not _named(req.segs) or across):
            raise Refusal("a confidential scope is fenced from this run: only repos/OWNER/NAME/…, and no timeline, "
                          "events, forks, parent, sub-issues, dependencies or compare across repositories")
        if write and [s.lower() for s in tail] == ["pulls"] and (req.query or isinstance(req.body, dict) and (
                "head_repo" in req.body or ":" in str(req.body.get("head", "")))):
            raise Refusal("a confidential scope is fenced from this run: a pull request's head is a branch of its own "
                          "repository (no head_repo, no OWNER: before the branch, no field in a query string)")
        if ctx.slugs is None or _slug_hit("\n".join(out) + "\n" + (stdin or b"").decode("ascii"), ctx.slugs):
            raise Refusal("it names a repository of a confidential scope, or which ones are fenced is unknown")
    return Verdict(out, "", write, stdin, (_slug("/".join(req.segs[1:3])),) if ctx.unattended and write else ())


def judge(words: list, ctx: "Context | None" = None, load: "Callable | None" = None) -> Verdict:
    """The verdict on gh's WORDS (argv after `gh`) in CTX (the strictest when None): the words to run, or one refusal
    line. LOAD(name) gives the bytes of a file `gh api` names, `-` the caller's stdin, or raises OSError; with none,
    such a call refuses."""
    ctx = Context() if ctx is None else ctx
    t = table()
    if t is None:
        return Verdict(None, "gh: refused: the gate's table does not read")
    verbs, aliases = t
    if not words or words[0].startswith("-"):
        return Verdict(None, "gh: refused: a flag before the verb path (write `gh pr view -R o/r`), or no verb")
    found = verb(words, verbs, aliases)
    lead = next((i for i, w in enumerate(words[:2]) if w.startswith("-")), 2)   # a flag there may glue a value on
    if found is None:
        return Verdict(None, "gh %s: refused: not a verb of the gate's table (a user's alias or an extension is "
                             "refused; a flag inside the verb path too)" % " ".join(map(_shown, words[:lead])))
    path, n = found
    name = "gh " + " ".join(path)
    if path == ("api",):
        try:
            return judge_api(words[n:], verbs[path], ctx, load)
        except Refusal as e:
            return Verdict(None, f"{name}: refused: {e}")
    got = read(words[n:], verbs[path])
    if isinstance(got, str):
        return Verdict(None, f"{name}: refused: {got}")
    given, pos = got
    if pos and any(len(v) > len(path) and v[:len(path)] == path for v in verbs):
        return Verdict(None, f"{name}: refused: it takes no argument, and gh would read one as a verb under it: write "
                             "that verb before any flag")
    # a bare `repo sync` moves the local checkout's branch, and `issue develop --list` reads
    write = path not in READS and not _row(path, HOST_ONLY, verbs) \
        and not (path == ("issue", "develop") and "list" in given) and not (path == ("repo", "sync") and not pos)
    for cols, why in ((ALWAYS, None), (UNATTENDED if ctx.unattended else {}, "unattended: ")):
        hit = _row(path, cols, verbs)
        if hit:
            return Verdict(None, f"{name}: refused: {why or ''}{cols[hit]}")
    if ctx.unattended and "web" in given:
        return Verdict(None, f"{name}: refused: unattended: --web opens a browser on this host")
    flagged, why = ALWAYS_FLAGS.get(path, ((), ""))
    if any(f in given for f in flagged):
        return Verdict(None, f"{name}: refused: {why}")
    flagged, why = UNATTENDED_FLAGS.get(path, ((), ""))
    if ctx.unattended and any(f in given for f in flagged):
        return Verdict(None, f"{name}: refused: unattended: {why}")
    if ctx.unattended and path == ("repo", "sync") and (pos or "force" in given):
        return Verdict(None, f"{name}: refused: unattended: a remote branch moved or a branch reset (push this run's "
                             "own branch with git)")
    if ctx.fenced and _row(path, WIDE, verbs):
        return Verdict(None, f"{name}: refused: it reads every repository the login reaches, and a confidential "
                             "scope is fenced from this run")
    if ctx.remote_only:
        if not _row(path, REMOTE_SAFE, verbs):
            return Verdict(None, f"{name}: refused: it touches this host's files or runs git (remote-only)")
        local = sorted(f for f in given if f not in FILE_READS and (f in LOCAL_FLAGS or verbs[path][f][1] == "f"))
        if local:
            return Verdict(None, f"{name}: refused: --{local[0]} touches this host's files (remote-only)")
        if any(words[i][at:end] not in ctx.files for i, at, end in file_words(words)):
            return Verdict(None, f"{name}: refused: it reads a file outside the run's own folder (remote-only)")
    if write and _reads_env(given):
        return Verdict(None, f"{name}: refused: {JQ_ENV}")
    out = list(words)
    repo = given.get("repo") if isinstance(given.get("repo"), str) else ctx.repo
    own = _own_repo(repo, ctx)
    if path == ("issue", "edit") and any(_url(t) is not None for t in pos):
        own = any(_reaches_own(t, ctx, False) for t in pos)   # gh takes every number to the URL's repository
    here = any(_reaches_own(t, ctx, own) for t in pos) if pos else own
    if ctx.unattended and write:
        if path in DRAFTS and "draft" not in given and here:
            out[n:n] = ["--draft"]   # pr revert opens its pull request in the reverted one's repository
        elif path in (("label", "edit"), ("label", "delete")) and own and pos and pos[0].lower() in HOLD_LABELS:
            return Verdict(None, f"{name}: refused: the {pos[0]} label holds pull requests, the run's own among "
                                 "them (automerge.yml)")
        elif here and _holds(given.get("remove-label")):
            return Verdict(None, f"{name}: refused: a hold label keeps a pull request of this repository from landing "
                                 "(automerge.yml)")
        elif path in BRAKE and ((own and not pos) or any(names_own(t, ctx, own) for t in pos)):
            return Verdict(None, f"{name}: refused: it would write the run's own pull request (its body, title, "
                                 "comments and state are /finish's; "
                                 "docs/todo-parked-2026-12-27.md [run-pr-body])")
    reached = (_slug(_repo_path(repo)), *((_url(t) or ("",))[0] for t in pos)) if ctx.unattended and write else ()
    return Verdict(out, "", write, reached=tuple(dict.fromkeys(filter(None, reached))))


if __name__ == "__main__":
    # a file, not stdin: shakedown reads a hooks/ file whose main reads stdin as a hook to wire
    if sys.argv[1:2] == ["snapshot"] and len(sys.argv) == 4:
        with open(sys.argv[3], encoding="utf-8") as f:
            sys.stdout.write(snapshot(f.read(), sys.argv[2]))
    elif sys.argv[1:2] == ["snapshot"] and len(sys.argv) == 3:
        sys.stdout.write(snapshot(reference(), sys.argv[2]))
    else:
        sys.exit("usage: gh_policy.py snapshot VERSION [REFERENCE] > gh_reference.tsv")
