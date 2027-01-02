"""The gh gate: what a `gh` a run starts by name goes through (docs/vendor-github-parity-redo-2026-12-21.md, S11 to
S13).

`gh` beside this file, first on a run's PATH, starts it with the call's final words. It reads the context, asks
`gh_policy.judge()` (the one table, hooks/gh_policy.py) and runs the next gh on PATH with the words the verdict gives,
or prints one refusal line and exits 1. It reads no shell text, and it fails closed: no core, a torn registry, git not
answering, a crash (R3).

- The context (R19) comes from the run record (the core's run_context) and never from the environment: this process
  drops all of its own but KEPT before the core loads, so a `CLAUDE_REPOS_JSON`, `REGATTA_CONFIG` or `HOME` put before
  a call moves neither the registry nor the record. The call's folder, git reads in the caller's environment, as the
  gh it starts will (`GIT_DIR`, `cd -P`, `env -C`).
- The fence (R10): a confidential scope is open only where every key of the record, the repositories its sessions
  started in, is inside it. Fenced, the words, GH_REPO and, where neither it nor -R names a repository, every
  remote and `gh-resolved` key of the folder name no repository of such a scope; `fenced_words()` holds main's word rules.
  A verb that may run git refuses where git's config, in the call's folder, rewrites one repository's address into
  another's, and one that clones where that config holds a remote of such a scope, which the clone would take first.
  GitHub is asked nothing: a former name or a fork of a fenced repository passes, as on main, and so does one the
  registry gives no `github`.
- The run's own pull request (R9), which a run nobody watches does not write: one in the
  run's own repository whose head is there too, a branch the record pairs with it or the one checked out where gh is
  called. Only where the verdict hangs on it
  is GitHub asked, with the call's own login: for the own repository's present name and each branch's pull requests, and
  for the present name of another repository the write names, which may be the own by a former one. No answer refuses.
  With no pair, or pairs of two repositories, every write the brake could name refuses and each new pull request is a
  draft. A branch made or renamed since, where gh is called elsewhere, is not known as the run's.
- The repository (R11): -R or GH_REPO, OWNER/NAME with no host, both only when alike, handed on as GH_REPO. A call
  that names none reaches the folder's by gh's own reading; `{owner}/{repo}` is the one its remotes name on github.com.
- Identity (R11, R20): the caller's token, config and host names go. A write carries the machine account's token
  (`common.voice_token()`; none, no write), every other call the host's login, from the login's own gh config whatever
  the caller's HOME says; a verb that would change that login or this host refuses where the caller names another.
  `gh-owner` beside `gh` starts this gate with the host's login on a write too, in an attended session and for a call
  the owner was asked about (`owned()`, R12).

Remote-only (S6, R15): a call whose record says so comes from a vendor's sandboxed turn, whose files are the turn's to
plant, so the gh past this gate starts in an empty folder of this login's own, finds a git that knows nothing
(`no-git/git`) and is this process's child, whose folder goes with it. The words name what gh would take from the folder
(`completed()`): the run's repository, as the registry has it, and its start branch. A file a call reads is read here,
under the record's `roots` and through no link (`take()`), and gh gets a private copy. Where gh finds no network, the line
after its own says how Antigravity's sandbox is left (`HINT`).

`gh help` of gh's own verbs and topics and `gh version` print, and can name no repository: they pass in any context.

Outside it (R5): a gh started by its path, a process that drops the no-token value or reads a credential, one that
writes its own record, a git put first on PATH that answers the gate otherwise than gh.
"""
import contextlib
import fnmatch
import io
import json
import os
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from typing import BinaryIO, Callable, NamedTuple
from urllib.parse import quote, unquote, urlsplit

HERE = os.path.dirname(os.path.realpath(__file__))   # PATH may name the folder by a link
DROPPED = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_CONFIG_DIR", "GH_HOST")
# what this process's own environment keeps: the last two are where a Linux host's gh finds its keyring
KEPT = ("PATH", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE", "DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")
MAX_BYTES = 16 * 1024 * 1024   # a body or field file past this is refused: GitHub takes far less
ASSET_BYTES = 1 << 31   # a release's asset: GitHub's own limit
REMOTE = "REGATTA_GH_REMOTE_ONLY"   # set on a sandboxed turn by its launcher (wharf-runs' lib/ghgate.py): it only narrows
HOPS = "REGATTA_GH_GATE_HOPS"   # how many gates a call came through, each started by the gh of the one before
MAX_HOPS = 4
MARK = b"\n# The gh gate "       # the second line of the program beside this file, which any gate's has
# gh's help topics
HELP = {"accessibility", "actions", "environment", "exit-codes", "formatting", "mintty", "reference", "telemetry"}
SLUG_RE = re.compile(r"(?!\.+/)[A-Za-z0-9_.-]+/(?!\.+$)[A-Za-z0-9_.-]+")   # a name of dots alone is a path step
GIT_WAIT = 20   # seconds for one git answer
ASK_WAIT = 60   # seconds for one of GitHub's
UNSAID = "GitHub did not say which repository or pull request this is; try again"
# two names of no repository (GitHub takes no owner that starts with a hyphen): an own one no call reaches, and the
# folder's while it does not matter
NOWHERE, FOLDER = "-/own", "-/folder"
NO_GIT = os.path.join(HERE, "no-git")   # first on the PATH of a remote-only gh
ENDS = (signal.SIGTERM, signal.SIGHUP)
# gh's words where the request never left: a name not found, no connection, a proxy that is not there or refuses the tunnel
# (its status alone). Never those of one cut off (EOF, a reset, a timeout): GitHub may have done it, and it would be run twice
OFFLINE = re.compile(rb'error connecting to |": (?:proxyconnect |dial tcp |(?:Forbidden|Proxy Authentication Required|'
                     rb'Method Not Allowed|Bad Gateway|Service Unavailable|Gateway Timeout)\s*$)', re.M)
HINT = ("no network here: Antigravity's sandbox has none, so run it with BypassSandbox true (if it had that, see "
        "what it did before a second try), as one plain command (no pipe, redirect, variable or second command) that starts "
        "with this path: %s" % os.path.join(HERE, "gh"))
UNRECORDED = ("this turn's run record was not found, and nothing was done: inside Antigravity's sandbox, run it with BypassSandbox "
              "true, as one plain command that starts with this path: %s; outside it, try again" % os.path.join(HERE, "gh"))
UNTAGGED = ("GitHub has no such tag: add --target <branch or commit> to have GitHub make it there, or push it first (the gate "
            "adds --verify-tag, since a tag made here and never pushed would else land on the default branch)")
FENCED = "a confidential scope is fenced from this run: "
# the `repo` verbs whose argument is a repository, which gh completes with its login where it names no owner
REPO_ARG = ("view", "clone", "archive", "unarchive", "delete", "edit", "sync", "set-default")
# the flags of git's own that a fenced clone takes, each written whole
CLONE_FLAG_RE = re.compile(r"-[bnqv]|--(depth|shallow-since|branch|(no-)?single-branch|no-tags|filter|no-checkout|sparse|"
                           r"bare|quiet|verbose|progress)(=.*)?", re.S)
# what a list joins into a search unescaped: run_gh's QUALIFIER_FLAGS, and the flags its read list never took
QUALIFIERS = ("label", "author", "head", "base", "assignee", "app", "mention", "milestone", "category", "type")


class Refused(Exception):
    """Why the gate refuses: one line, which never names a fenced repository."""


class Call(NamedTuple):
    path: tuple = ()   # the verb path, () where the table has none
    named: str = ""    # the repository -R or GH_REPO names, "" with none
    given: dict = {}   # its flags as gh_policy reads them, {} where they do not read (`gh api`'s given twice)
    pos: tuple = ()    # its positionals


def settle() -> dict:
    """The caller's environment; this process's own is cut to KEPT and the core's folders go on sys.path."""
    caller = dict(os.environ)
    for k in set(os.environ) - set(KEPT):
        del os.environ[k]
    sys.path[:0] = [os.path.join(HERE, "..", "hooks"), os.path.join(HERE, "..", "lib")]
    import core_path   # the core beside this module, else as the login's own config names it
    core_path.add()
    import run_context
    os.environ["HOME"] = run_context.login_home()
    return caller


def takes(entry: str, key: str, bases: list) -> bool:
    """True when a scope's `repos` ENTRY takes KEY by its text alone: main's common.entry_takes less its looks at the
    disk, which is the run's. BASES: the projects folder, as named and resolved."""
    names = [key]
    if os.path.isabs(entry) and not os.path.isabs(key):
        names += [os.path.normpath(os.path.join(b, key)) for b in bases]   # "." is the projects folder, in no `<it>/*`
    return (entry.rstrip("/") or entry) in names or any(fnmatch.fnmatchcase(n, entry) for n in names if any(
        c in entry for c in "*?["))


def fence(record: dict) -> tuple:
    """(fenced, slugs) for the RECORD's keys, from one read of the registry: fenced where a confidential scope takes
    not every key, slugs what main's run_gh.gh_fence gives for each such scope. No git runs, and with no confidential
    scope no key is read."""
    import common
    import run_gh
    read = common.read_registry()
    if read[1]:
        raise Refused("the scope registry does not read, so what is confidential is unknown")
    scopes = common.confidential_scopes(reg=read[0] or {})
    if not scopes:
        return False, frozenset()
    # "" is in no scope; a core from before S14 gives no keys. An absolute key is a real path: one that is a link by
    # now names another folder
    keys = [""] if record["fence_all"] or not record.get("keys") else [
        "" if os.path.isabs(k) and os.path.realpath(k) != k else k for k in record["keys"]]
    bases = [str(common.PROJECTS), str(common.PROJECTS.resolve())]
    fences = []
    for name, scope in scopes.items():
        repos = scope.get("repos") or []
        if all(k and any(takes(e, k, bases) for e in repos) for k in keys):
            continue
        # an entry's path may be a link by now, which gh_fence follows: its name under the projects folder stands too
        repos = repos + [e[len(b):].strip("/") for e in repos for b in bases
                         if e.startswith(b + "/") and not common.is_glob(e)]
        fences.append(run_gh.gh_fence(common, "", ({**read[0], "scopes": {name: {**scope, "repos": repos}}}, False)))
    if None in fences:
        raise Refused("the scope registry does not read, so what is confidential is unknown")
    return bool(fences), frozenset().union(*(f[1] for f in fences))


def ask_git(caller: dict, *args: str, needs_repo: bool = True) -> str:
    """What git prints for ARGS in the call's folder, "" for a config key no file sets, a HEAD on no branch and, where
    the answer NEEDS_REPO, outside a repository."""
    r = subprocess.run(["git", *args], capture_output=True, timeout=GIT_WAIT, stdin=subprocess.DEVNULL,
                       env={**caller, "LC_ALL": "C", "LANGUAGE": "C"})  # cq: git-wrapper gh's git, in its environment
    none = args[0] in ("config", "symbolic-ref") and r.returncode == 1 and not r.stdout   # no such key, no branch
    # a `.git` file naming a folder that is gone is no repository either; git 2.56 says that one in words of its own
    outside = b"not a git repository" in r.stderr or r.stderr.startswith(
        b"fatal: gitfile does not point to a valid repository: ")
    if r.returncode and not none and not (needs_repo and outside):
        raise Refused("git does not say which repository this folder is")
    return os.fsdecode(r.stdout)


def remotes(caller: dict) -> tuple:
    """What names the repository gh reads in the call's folder: (`git remote -v`, url rewrites applied; the
    `gh-resolved` keys, which it never prints). Both empty outside a repository."""
    return (ask_git(caller, "remote", "-v"),
            ask_git(caller, "config", "--get-regexp", r"^remote\..*\.gh-resolved$"))


def git_config(caller: dict, keys: str) -> str:
    """Each key KEYS matches and its value, as a git started in the call's folder reads them, in a repository or not.
    GIT_CONFIG goes: it moves `git config` alone."""
    return ask_git({k: v for k, v in caller.items() if k != "GIT_CONFIG"}, "config", "--null", "--get-regexp", keys,
                   needs_repo=False)


def rewrites(caller: dict) -> bool:
    """True where git's config, from a file or the caller's variables, turns an address into another repository's: a
    `url.<base>.insteadOf` whose base and value differ past the host. A change of protocol or login alone does not."""
    def path(url: str) -> str:
        return re.sub(r"^(?:[a-z][a-z0-9+.-]*://[^/]*|[^:/]*:)?/*", "", url, flags=re.I).lower()

    for row in git_config(caller, r"^url\..*\.(push)?insteadof$").split("\0"):
        key, _, val = row.partition("\n")
        if path(key[len("url."):].rpartition(".")[0]) != path(val):
            return True
    return False


def address(text: str) -> str:
    """OWNER/NAME of a URL, `[user@]host:owner/name` or `[HOST/]OWNER/NAME` as gh cuts it (decoded; more path and a
    query dropped), "" where fewer than two parts name no repository. What it gives may be no plain name."""
    if re.match(r"[^/]+:", text) and not re.match(r"[a-z][a-z0-9+.-]*://|https?:", text, re.I):
        text = "ssh://" + text.replace(":", "/", 1)   # git's scp form
    if re.match(r"[a-z][a-z0-9+.-]*:", text, re.I):
        try:
            parts = [p for p in unquote(urlsplit(text).path).split("/") if p]
        except ValueError:
            return ""
    else:
        parts = text.split("/")
        parts = parts[1:] if len(parts) == 3 else parts if len(parts) == 2 else []
    return "/".join(parts[:2]).removesuffix(".git") if len(parts) > 1 else ""


def on_github(url: str) -> "str | None":
    """OWNER/NAME of a remote's URL on github.com, an ssh alias of it resolved as the core does; "" for a path or
    another host's, None where that is not known or it holds no plain name."""
    import common
    m = re.match(r"(?:([a-z][a-z0-9+.-]*)://(?:[^/]*@)?|(?:[^@:/]+@)?(?=[^:/]+:))(\[[^]]*\]|[^:/-][^:/]*)", url, re.I)
    if not m or m.group(2).lower().rstrip(".") == "gist.github.com":   # no repository
        return ""
    if m.group(2)[0] == "[":   # [IPv6] is another host; scp's [host:port] may be github.com
        return "" if m.group(2).count(":") > 1 else None
    if not m.group(1) and url[m.end(2):].startswith(("::", "://")):   # `ext::…`, `file:///…`: no host for ssh to know
        return ""
    if m.group(2).lower().rstrip(".") not in ("github.com", "www.github.com", "ssh.github.com"):
        alias = "ssh" in (m.group(1) or "ssh").lower() and common._on_github(".", "git@%s:" % m.group(2))
        if not alias:
            return None if alias is None else ""
    slug = address(url)
    return slug if SLUG_RE.fullmatch(slug) else None


def one_repo(listed: str, resolved: str, caller: dict) -> str:
    """The one repository on github.com that remotes()' two texts name, "" with none, several or one not known. A
    `gh-resolved` name counts on a remote of github.com alone. An ssh alias is read in the caller's environment too."""
    rows = dict.fromkeys(tuple(row.rsplit(" (", 1)[0].partition("\t")[::2]) for row in listed.splitlines())
    own = dict(os.environ)
    try:
        os.environ.clear()
        os.environ.update(caller)
        at = [(name, on_github(url)) for name, url in rows]
    finally:
        os.environ.clear()
        os.environ.update(own)
    slugs = [slug for _, slug in at]
    for row in resolved.splitlines():
        key, _, val = row.partition(".gh-resolved")
        on = [slug for name, slug in at if "remote." + name == key]
        if val.strip() != "base" and set(on) != {""}:   # {""}: a remote of another host, whose name says nothing here
            slugs.append(val.strip() if any(on) and SLUG_RE.fullmatch(val.strip()) else None)
    found = {slug.lower(): slug for slug in slugs if slug}
    return found.popitem()[1] if len(found) == 1 and None not in slugs else ""


def fenced_words(call: Call, words: list, texts: list, slugs: frozenset) -> None:
    """Main's word rules under a confidential fence (R10), wider than the policy's own; TEXTS is what else names the
    repository. Raises Refused."""
    from run_gh import _slug_hit
    if "search" in call.given or "org" in call.given:
        raise Refused(FENCED + "no --search and no --org, which reach every repository of an owner")
    if call.path[-1:] == ("list",) and any(re.search(r"[()\s]", call.given.get(f, "")) for f in QUALIFIERS):
        raise Refused(FENCED + "no blank or parenthesis in what a list filters by")
    if call.path in [("repo", v) for v in REPO_ARG] and call.pos and not SLUG_RE.fullmatch(address(call.pos[0])):
        raise Refused(FENCED + "name the repository as OWNER/NAME")
    # git's config, a template folder or a submodule reaches a repository with no slug written whole
    if call.path == ("repo", "clone") and any(a.startswith("-") and not CLONE_FLAG_RE.fullmatch(a) for a in call.pos):
        raise Refused(FENCED + "of git's own flags a clone takes only those on its depth, branch, filter and output")
    if call.path == ("pr", "create") and ":" in call.given.get("head", ""):
        raise Refused(FENCED + "a pull request's head is a branch of its own repository")
    if call.path[:1] == ("discussion",) and any(not re.fullmatch(r"#?[0-9]+|https?://.+", a, re.I) for a in call.pos):
        raise Refused(FENCED + "name a discussion by its number or URL (a comment's ID names no repository)")
    if call.path == ("skill", "publish") and call.pos:   # it publishes to the remotes of the folder it names
        raise Refused(FENCED + "run skill publish inside the folder it publishes, and name none")
    if _slug_hit("\n".join([" ".join(words), *texts]), slugs):
        raise Refused("it names a repository of a confidential scope, or its folder's remotes do")


def parse(words: list, caller: dict) -> Call:
    """The verb, its words and the repository the call names; what gh_policy refuses is left for its own words."""
    import gh_policy
    verbs, aliases = gh_policy.table()
    found = gh_policy.verb(words, verbs, aliases)
    if found is None:
        return Call()
    path, n = found
    got = gh_policy.read(words[n:], verbs[path])
    given, pos = ({}, []) if isinstance(got, str) else got
    flag = given.get("repo", "")
    env_repo = caller.get("GH_REPO", "")
    for val in filter(None, (flag, env_repo)):
        if not SLUG_RE.fullmatch(val):
            raise Refused("-R and GH_REPO name a repository as OWNER/NAME, with no host and no URL")
    if flag and env_repo and flag.lower() != env_repo.lower():
        raise Refused("-R and GH_REPO name two repositories: give one")
    # a verb with no -R does not read GH_REPO either (`repo view`): gh takes the folder's repository
    return Call(path, flag or (env_repo if path == ("api",) or "repo" in verbs[path] else ""), given, tuple(pos))


def home_repo(record: dict) -> str:
    """The repository a remote-only turn started in, "" unknown: what the registry gives its folder's key, else what its
    own record holds, never a session's above it."""
    import common
    repos = (common.read_registry()[0] or {}).get("repos")
    row = repos.get(next(iter(record["roots"].values()), None)) if isinstance(repos, dict) else None
    named = [row.get("github") if isinstance(row, dict) else None] + [slug for slug, _ in record["turn_own"]]
    return next((slug for slug in named if isinstance(slug, str) and SLUG_RE.fullmatch(slug)), "")


def completed(words: list, call: Call, record: dict, caller: dict) -> tuple:
    """(WORDS, their Call) with what gh takes from its folder written out, since a remote-only one's says nothing: the
    run's repository where none is named, and the run's branch for a verb that takes one and has no selector. A release's
    tag must be GitHub's or its target named: gh asks git for one never pushed, and would tag the default branch."""
    import gh_policy
    verbs, aliases = gh_policy.table()
    home, add = home_repo(record), []
    branch = record["turn_own"][0][1] if record["turn_own"] else ""
    path, n = gh_policy.verb(words, verbs, aliases) or ((), 0)
    if path in gh_policy.TAKES_REPO and not call.pos and home:
        add = [home]
    elif path == ("pr", "status") and "repo" not in call.given and (call.named or home):
        add = ["--repo", call.named or home]   # without it gh asks for the checked-out branch
    elif path == ("release", "create") and call.pos and not {"repo", "target", "verify-tag"} & set(call.given):
        add = ["--verify-tag"]   # with -R gh asks no git on any road
    elif home and branch and (call.named or home).lower() == home.lower():
        if path == ("pr", "create") and "head" not in call.given:
            add = ["--head", branch]
        elif path in gh_policy.TAKES_BRANCH and not call.pos and not {"repo", "default"} & set(call.given):
            # beside -R gh wants one named, and `ruleset check --default` names its own
            add = [branch]
    if add:
        words = words[:n] + add + words[n:]
        call = parse(words, caller)
    reads = path == ("api",) or path in verbs and "repo" in verbs[path]
    return words, call._replace(named=call.named or home) if reads else call


def landed(path: str) -> str:
    """The real path of PATH; its text alone under the NAS root, which a hung share would hold the caller at."""
    import nolookup
    land = getattr(nolookup, "land", None)   # an older core has none
    return land(path)[0] if land else os.path.realpath(path)


def cap(words: list) -> int:
    """The most bytes a file the call WORDS names may hold."""
    import gh_policy
    found = gh_policy.verb(words, *gh_policy.table())
    return ASSET_BYTES if found and found[0] == ("release", "create") else MAX_BYTES


def opened(name: str, cwd: str, roots: "dict | list", most: int = MAX_BYTES) -> int:
    """A descriptor of the regular file NAME, as CWD reads it, which lies under one of ROOTS and in no `.git` and holds
    MOST bytes at most. It is opened from that root down, a folder at a time and through no link: the turn may put one
    there after the look."""
    real = landed(os.path.join(cwd, name))
    top = next((t for t in map(landed, roots) if real.startswith(t.rstrip("/") + "/")), None)
    parts = real[len(top.rstrip("/")) + 1:].split("/") if top else []
    if not parts or ".git" in map(str.casefold, parts):   # a Mac's disk opens `.GIT` too
        raise Refused("a file it names is outside the run's own folder")
    fd = os.open(top, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for i, part in enumerate(parts):
            kind = os.O_DIRECTORY if i + 1 < len(parts) else os.O_NONBLOCK | os.O_NOCTTY   # a FIFO never waits
            above, fd = fd, os.open(part, os.O_RDONLY | os.O_NOFOLLOW | kind, dir_fd=fd)
            os.close(above)
        found = os.fstat(fd)
        if not stat.S_ISREG(found.st_mode) or found.st_nlink > 1:   # a hard link may be to a file outside
            raise Refused("a file it names is no regular file of one name")
        if found.st_size > most:
            raise Refused("a file it names is over %d MB" % (most >> 20))
        held, fd = fd, -1
        return held
    except OSError:
        raise Refused("a file it names does not read") from None
    finally:
        if fd >= 0:
            os.close(fd)


def poured(fd: int, out: BinaryIO, most: int) -> None:
    """What the descriptor FD reads, written to OUT; FD is closed. The file may grow after opened()'s look."""
    size = 0
    try:
        while size <= most:
            try:
                part = os.read(fd, 1 << 20)
            except OSError:
                raise Refused("a file it names does not read") from None
            if not part:
                return
            out.write(part)
            size += len(part)
    finally:
        os.close(fd)
    raise Refused("a file it names is over %d MB" % (most >> 20))


def take(name: str, cwd: str, roots: "dict | list") -> bytes:
    """The bytes of the file NAME that opened() lets through, a body's or a field's."""
    data = io.BytesIO()
    poured(opened(name, cwd, roots), data, MAX_BYTES)
    return data.getvalue()


def placed(words: list, cwd: str, roots: dict, folder: str) -> tuple:
    """(WORDS, the names) with each file they read copied into FOLDER under its own name and named there."""
    import gh_policy
    words, names, most = list(words), [], cap(words)
    for at, (i, start, end) in enumerate(gh_policy.file_words(words)):   # one file at most in a word
        name = words[i][start:end]
        fd = opened(name, cwd, roots, most)
        copy = os.path.join(folder, str(at), os.path.basename(name))
        os.mkdir(os.path.dirname(copy))
        with open(copy, "xb") as f:
            poured(fd, f, most)
        words[i] = words[i][:start] + copy + words[i][end:]
        names.append(copy)
    return words, frozenset(names)


def lodge(caller: dict) -> tempfile.TemporaryDirectory:
    """A folder for one remote-only call, under the login's own state, where no turn writes and never in a TMPDIR one
    may: `at`, the empty one this process now stands in, `files`, and `own`, where gh keeps its cache and temp files. CALLER,
    gh's environment, finds NO_GIT's git, this login's home (its keyring's), and no prompt, editor, pager or browser: the
    turn may hold the terminal of this call."""
    import run_context
    above = os.path.join(run_context.login_home(), ".local", "state", "regatta", "gh-remote")
    for num in ENDS:   # by an exit of its own, which removes the folder
        signal.signal(num, lambda n, _: sys.exit(128 + n))
    try:
        os.makedirs(above, mode=0o700, exist_ok=True)
        for old in os.scandir(above):   # what a killed call left
            with contextlib.suppress(FileNotFoundError):   # another call's, gone since the listing
                if old.name.startswith("call-") and old.stat(follow_symlinks=False).st_mtime < time.time() - 86400:
                    shutil.rmtree(old.path, ignore_errors=True)
        box = tempfile.TemporaryDirectory(dir=above, prefix="call-")
        for name in ("at", "files", "own"):
            os.mkdir(os.path.join(box.name, name))
        os.chdir(os.path.join(box.name, "at"))
    except OSError as e:   # a sandbox that closes the login's home, so one with no network either
        raise Refused("no folder of its own to run in (%s); %s" % (e.strerror, HINT)) from e
    for name in ("XDG_CONFIG_HOME", "GH_FORCE_TTY"):
        caller.pop(name, None)
    caller.update(dict.fromkeys(("TMPDIR", "XDG_CACHE_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"), os.path.join(box.name, "own")),
                  PATH=NO_GIT + os.pathsep + (caller.get("PATH") or os.defpath), PWD=os.getcwd(),
                  HOME=run_context.login_home(), GH_PROMPT_DISABLED="1", GH_EDITOR="false", GH_BROWSER="false", GH_PAGER="cat")
    return box


def next_gh() -> str:
    """The first gh on PATH that is no gate's, known by its program (the core knows a gate's folder by a file that
    may be damaged, and no link to one): two gates would start each other without end."""
    for d in (os.environ.get("PATH") or os.devnull).split(os.pathsep):   # no PATH names no folder, not this one
        gh = os.path.join(d or ".", "gh")
        if os.path.isfile(gh) and os.access(gh, os.X_OK):
            try:
                with open(gh, "rb") as f:
                    if MARK not in f.read(200):
                        return gh
            except OSError as e:
                raise Refused("the next gh on PATH, %s, does not read (%s)" % (gh, e.strerror)) from e
    raise Refused("no gh on PATH past the gate")


def hops(caller: dict) -> int:
    n = caller.get(HOPS, "")
    return int(n) if re.fullmatch("[0-9]{1,3}", n) else 0


def identity(caller: dict, write: bool, call: Call) -> dict:
    """The environment gh runs in: the caller's less DROPPED, github.com its host, the login's own gh config, and a
    write with the machine's token."""
    import common
    import gh_policy
    import run_context
    config = os.path.join(run_context.login_home(), ".config", "gh")
    # each place the caller names, not only the one gh would take: these verbs write beside the config too
    theirs = [os.path.join(caller.get("HOME") or os.devnull, ".config", "gh"), caller.get("GH_CONFIG_DIR") or config,
              os.path.join(caller["XDG_CONFIG_HOME"], "gh") if caller.get("XDG_CONFIG_HOME") else config]
    if call.path and gh_policy._row(call.path, gh_policy.HOST_ONLY, gh_policy.table()[0]) \
            and any(os.path.realpath(t) != os.path.realpath(config) for t in theirs):
        raise Refused("this verb changes or uses the host's own login, and HOME, XDG_CONFIG_HOME or GH_CONFIG_DIR names "
                      "another place")
    env = {k: v for k, v in caller.items() if k not in DROPPED}
    env[HOPS] = str(hops(caller) + 1)
    env["GH_CONFIG_DIR"] = config
    env["GH_HOST"] = "github.com"   # else gh takes the one host it is signed in to, whichever that is
    if call.named:
        env["GH_REPO"] = call.named
    if write:
        token = common.voice_token()
        if not token:
            raise Refused("a write goes out as the machine account, and this host holds no login of it (the registry's "
                          "machine_account, in git's credentials or gh's own)")
        env["GH_TOKEN"] = token
    return env


def asker(gh: str, env: dict, remote: bool = False) -> Callable:
    """ask(path): GitHub's JSON for one REST read, through GH in ENV, asked once; None for a 404. Raises Refused where
    GitHub does not answer, with HINT where REMOTE and offline."""
    env = {k: v for k, v in env.items() if k not in ("GH_FORCE_TTY", "CLICOLOR_FORCE", "GH_DEBUG", "DEBUG")}
    seen = {}

    def ask(path: str) -> "dict | list | None":
        if path not in seen:
            try:
                r = subprocess.run([gh, "api", path], capture_output=True, timeout=ASK_WAIT, stdin=subprocess.DEVNULL,
                                   env=env)
                gone = r.returncode and b"(HTTP 404)" in r.stderr
                if r.returncode and not gone:
                    raise Refused(HINT if remote and OFFLINE.search(r.stderr) else UNSAID)
                seen[path] = None if gone else json.loads(r.stdout)
            except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
                raise Refused(UNSAID) from None
        return seen[path]
    return ask


def name_now(slug: str, ask: Callable) -> str:
    """The present OWNER/NAME of SLUG, "" where the call's login sees no such repository."""
    if not SLUG_RE.fullmatch(slug):
        raise Refused("name the repository as OWNER/NAME")
    got = ask("repos/" + slug)
    now = got.get("full_name") if isinstance(got, dict) else "" if got is None else None
    if not isinstance(now, str) or now and not SLUG_RE.fullmatch(now):
        raise Refused(UNSAID)
    return now


def own_numbers(now: str, branches: list, ask: Callable) -> list:
    """The numbers of the pull requests of NOW, the own repository's present name, whose head is one of BRANCHES in it:
    a fork's branch may have the same name."""
    found = []
    for branch in branches:
        head = quote(os.fsencode(now.split("/")[0] + ":" + branch), safe="")   # GitHub drops a filter with no owner
        rows = ask("repos/%s/pulls?state=all&per_page=100&head=%s" % (now, head))
        try:
            found += [int(r["number"]) for r in rows
                      if str((r["head"]["repo"] or {}).get("full_name")).lower() == now.lower()]
        except (AttributeError, KeyError, TypeError, ValueError):
            raise Refused(UNSAID) from None
        if len(rows) >= 100:
            raise Refused("the run's branch has a hundred pull requests or more, and which are its own is not known: try "
                          "again with fewer")
    return found


def settled(words: list, ctx: NamedTuple, record: dict, load: Callable, caller: dict, folder_repo: Callable,
            asks: Callable) -> NamedTuple:
    """The policy's verdict on WORDS in CTX, the run's own repository and pull request filled in from RECORD (R9).
    FOLDER_REPO() names the repository the call's folder gives, "" unknown; ASKS() gives an asker. Each is called only
    where the verdict hangs on it."""
    from gh_policy import judge
    api, named = words[:1] == ["api"], bool(ctx.repo)
    # as if nothing of the run's were in reach: what this refuses stays refused, and no brake holds a read
    free = judge(words, ctx._replace(own_repo=NOWHERE, own_pr=0, repo=ctx.repo if api or named else FOLDER), load)
    if free.words is None or not free.write or not ctx.unattended:
        return free
    pairs = [] if record.get("own_unknown", True) else record["own"]
    if len({slug.lower() for slug, _ in pairs}) != 1 or not SLUG_RE.fullmatch(pairs[0][0]):
        return judge(words, ctx, load)   # the run's own is not known: any may be it
    mine, branches = pairs[0][0].lower(), [branch for _, branch in pairs]

    def judged(name: str, number: "int | None", repo: str) -> NamedTuple:
        """The verdict with NAME the own repository and NUMBER the own pull request: a refusal under any branch."""
        for branch in branches:
            v = judge(words, ctx._replace(own_repo=name, own_pr=number, branch=branch, repo=repo), load)
            if v.words is None:
                break
        return v

    def hangs(name: str, repo: str) -> bool:
        return judged(name, None, repo)[:4] != free[:4]

    repo, reached = ctx.repo, [r for r in free.reached if r not in (mine, FOLDER)]
    if not named and not api and hangs(mine, mine):
        repo = folder_repo()
        reached += [repo.lower()] if repo and repo.lower() != mine else []
    names = [mine] if hangs(mine, repo) else []
    reached = [r for r in reached if hangs(r, repo)]
    if not names and not reached:
        return free
    ask, unread = asks(), not ctx.remote_only

    def present() -> str:
        now = name_now(mine, ask)
        if not now:
            raise Refused(UNSAID)
        return now

    names += [r for r in reached if present().lower() == name_now(r, ask).lower()]
    v = free
    for name in names:
        v = judged(name, 0, repo)
        if v.words is not None and judged(name, None, repo).words is None:   # the branch checked out here counts too
            if unread:
                here, unread = ask_git(caller, "symbolic-ref", "-q", "HEAD").removesuffix("\n"), False
                branches += [here[len("refs/heads/"):]] if here.startswith("refs/heads/") else []
                v = judged(name, 0, repo)
            for number in own_numbers(present(), branches, ask):
                v = judged(name, number, repo)
                if v.words is None:
                    break
        if v.words is None:
            return v
    return v


def loader() -> Callable:
    """load(name): the bytes of a file, or of the caller's stdin for `-`, read once however often it is judged."""
    held = {}

    def load(name: str) -> bytes:
        if name not in held:
            data = bytearray()
            with open(0 if name == "-" else name, "rb", buffering=0, closefd=name != "-") as f:
                while len(data) <= MAX_BYTES:
                    part = f.read(1 << 20)
                    if part is None:   # a non-blocking stdin with more to come; its flag is every holder's, so it stays
                        select.select([f], [], [])
                    elif not part:
                        break
                    else:
                        data += part
            if len(data) > MAX_BYTES:
                raise OSError("too large")
            held[name] = bytes(data)
        return held[name]
    return load


def asks_help(words: list) -> bool:
    """True for `gh version` and `gh help` of one of gh's own verbs, groups or topics."""
    import gh_policy
    if words in (["version"], ["--version"], ["help"]):
        return True
    verbs, aliases = gh_policy.table()
    asked = gh_policy.expand(tuple(words[1:]), aliases)
    return words[:1] == ["help"] and (asked[0] in HELP and len(asked) == 1
                                      or any(v[:len(asked)] == asked for v in verbs))


def owned(words: list) -> list:
    """The words of a `gh-owner` call, its mark used up (R12); raises Refused without one."""
    import owner_mark
    if not owner_mark.session():
        raise Refused("the owner's login runs only in an attended session, and this call's run record names none")
    if words[:1] != [owner_mark.FLAG] or not owner_mark.take("".join(words[1:2]), words[2:]):
        raise Refused("the owner was not asked about this call: type it as one plain command, `gh-owner` and gh's words, "
                      "with no variable, pipe, path or second command, in ASCII on one line (other text: --body-file), and run "
                      "no other command until it is answered")
    return words[2:]


def not_the_machine(ask: Callable) -> None:
    """Raises Refused where the login gh has here, which ASK reads, is the machine account's: the owner said yes to
    another (R12)."""
    import common
    machine = (common.read_registry()[0] or {}).get("machine_account")
    try:
        login = ask("user")["login"].lower()
    except (Refused, AttributeError, KeyError, TypeError):
        raise Refused("GitHub did not say whose login this host's gh has; try again") from None
    if login == str(machine).strip().lower():
        raise Refused("this host's gh is signed in as the machine account, not the owner: run it on a host that holds the "
                      "owner's login")


def gate(words: list, owner: bool = False) -> tuple:
    """(the gh to run, its words, its environment, its stdin or None, its lodge() or None) for the call WORDS, with the
    host's login even on a write where it is OWNER's (gh_owner.py); raises Refused."""
    caller = settle()
    if owner:
        words = owned(words)
    import gh_policy
    import run_context
    gh = next_gh()
    if hops(caller) >= MAX_HOPS:
        raise Refused("this call came through the gate %d times (%s): the next gh on PATH, %s, may start the first one, "
                      "which is the gate" % (MAX_HOPS, HOPS, gh))
    os.environ["PATH"] = os.path.dirname(gh) + os.pathsep + os.environ["PATH"]   # the core's own gh is this one too
    if gh_policy.table() is None:   # it says why on stderr
        raise Refused("the gate's table does not read")
    if asks_help(words):
        return gh, words, identity(caller, False, Call()), None, None
    if owner:
        not_the_machine(asker(gh, identity(caller, False, Call())))
    record = run_context.read()
    remote, box, files = bool(record.get("remote_only")), None, frozenset()   # a core older than S6 says nothing
    if caller.get(REMOTE) and not remote:   # no record, or a damaged one: gh would run in the turn's own folder
        raise Refused(UNRECORDED)
    if remote and owner:
        raise Refused("the owner's login does not run from a vendor's turn")
    fenced, slugs = fence(record)
    call = parse(words, caller)
    if remote:
        cwd, box = os.getcwd(), lodge(caller)
        words, call = completed(words, call, record, caller)
    # a verb that changes or uses this host's login reads no folder: a torn checkout is no reason to refuse it (but an
    # `extension` verb under a fence, which clones)
    login = gh_policy._row(call.path, gh_policy.HOST_ONLY, gh_policy.table()[0])
    clones = call.path == ("repo", "clone") or call.path[:1] == ("extension",)
    listed, resolved = ("", "") if call.named or login or remote else remotes(caller)
    if fenced:
        # a new repository takes a remote's address from the login's own config before the one it is given
        standing = git_config(caller, r"^remote\..*\.(push)?url$") if clones else ""
        fenced_words(call, words, [caller.get("GH_REPO", ""), call.named, listed, resolved, standing], slugs)
        # a verb that may run git on an address: `git remote -v` shows no rewrite of one that is no remote
        remote_safe = gh_policy._row(call.path, gh_policy.REMOTE_SAFE, gh_policy.table()[0])
        if (clones or not login and not remote_safe) and rewrites(caller):
            raise Refused(FENCED + "git's config here rewrites one repository's address into another's (insteadOf)")
    # only a placeholder of `gh api` needs the name, and an ssh alias among the remotes may be slow to resolve
    fills = call.path == ("api",) and any(gh_policy.FILL_RE.search(w) for w in words)
    if remote:   # after the fence's own words, which judge a file's name as it was typed
        words, files = placed(words, cwd, record["roots"], os.path.join(box.name, "files"))
    ctx = gh_policy.Context(unattended=record["unattended"] is not None, fenced=fenced, slugs=slugs, remote_only=remote,
                            files=files,
                            repo=call.named or (one_repo(listed, resolved, caller) if fills else ""))
    verdict = settled(words, ctx, record, loader(), caller, lambda: one_repo(listed, resolved, caller),
                      lambda: asker(gh, identity(caller, True, call), remote))
    if verdict.words is None:
        raise Refused(verdict.why)
    # the record's word, or the environment's, which can only narrow (a session no hook stamped)
    if verdict.write and (record.get("gh_reads") or caller.get("REGATTA_GH_READS")):
        raise Refused("this run only reads GitHub (`dispatch --gh-reads`): its launcher posts for it, so put what you "
                      "would write in your last message")
    return gh, verdict.words, identity(caller, verdict.write and not owner, call), verdict.stdin, box


def away(gh: str, words: list, env: dict) -> int:
    """GH's exit code, run as a child in this folder: its lodge() is there to remove after it, and HINT to say where it
    found no network. Its stderr passes through as it comes."""
    tail, child, told = b"", [], []

    def end(*_):
        told.append(True)
        for p in child:
            p.terminate()
    # before gh starts, so none lands between; as functions, which an exec does not hand on
    signal.signal(signal.SIGINT, lambda *_: None)   # a terminal's goes to gh too, and its end is waited for
    for num in ENDS:
        signal.signal(num, end)
    with subprocess.Popen(["gh", *words], executable=gh, env=env, stderr=subprocess.PIPE) as p:
        child.append(p)
        if told:
            p.terminate()
        for part in iter(lambda: os.read(p.stderr.fileno(), 1 << 16), b""):
            tail = (tail + part)[-4096:]
            try:
                os.write(2, part)
            except OSError:   # its reader has gone; gh's pipe is still drained
                pass
    if p.returncode and OFFLINE.search(tail):
        raise Refused(HINT)
    if p.returncode and words[:1] == ["release"] and words[2:3] == ["--verify-tag"] and b"--verify-tag flag" in tail:
        raise Refused(UNTAGGED)
    return p.returncode if p.returncode >= 0 else 128 - p.returncode


def main(words: list, owner: bool = False) -> int:
    try:
        try:
            os.fstat(0)
        except OSError:
            os.open(os.devnull, os.O_RDONLY)   # a closed stdin: the body's file would take its number and lose it
        gh, words, env, stdin, box = gate(words, owner)
        if stdin is not None:
            # no pipe: a body may be larger than one holds
            with tempfile.TemporaryFile(dir=box.name if box else None) as f:
                f.write(stdin)
                f.seek(0)
                os.dup2(f.fileno(), 0)
        try:
            if box:   # Python goes on ignoring SIGPIPE: a reader gone must not end it before its folder does
                try:
                    return away(gh, words, env)
                finally:
                    shutil.rmtree(box.name, ignore_errors=True)   # goes past what does not go, as cleanup() does not
                    with contextlib.suppress(OSError):   # gh's own child may still write there: lodge() sweeps it, and gh's code stands
                        box.cleanup()
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)   # gh would inherit Python's ignoring it
            os.execve(gh, ["gh", *words], env)
        except OSError as e:
            raise Refused("the next gh on PATH, %s, does not start (%s)" % (gh, e.strerror)) from e
    except Refused as e:
        why = str(e)
    except ImportError as e:   # the core says what the host's config lacks and what repairs it
        why = "the gate could not load the core (%s)" % " ".join(str(e).split())
    except Exception as e:  # cq: broad-except a call that cannot be judged is refused, never passed on (R3)
        why = "the gate could not judge this call (%s)" % type(e).__name__
    if sys.stderr:   # closed, print() would take stdout
        try:
            print(why if why.startswith("gh ") or why.startswith("gh:") else
                  "%s: refused: %s" % ("gh-owner" if owner else "gh", why), file=sys.stderr, flush=True)
        except OSError:   # its reader has gone: python's own flush at exit would end this in 120
            os.dup2(os.open(os.devnull, os.O_WRONLY), 2)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
