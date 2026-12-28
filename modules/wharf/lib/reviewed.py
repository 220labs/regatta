"""Whether a `gh pr create` or `gh pr ready` may run from a checkout (docs/attended-review-split-2026-12-22.md, S5).

`judge(words, folder)` takes gh's words (argv after `gh`), already expanded by the shell that started the verb, and the
folder it runs in. It asks wharf-runs' `build-review covers --handoff` whether a review loop vouches for the commit at
HEAD, then holds the pull request to that commit and to the repo's main, the one base a loop reads. Where gh may run, it is
with the Verdict's own `words` and `body`, never the caller's: they name the head, or the pull request, that was judged.
`refusal()` is the reason alone, None where gh may run so. Every unknown refuses, but two: with no wharf-runs there is no loop to ask about,
and gh runs (R9), where one that is recorded and not found refuses; and a registry that does not read lists no repo as ours,
so a workflow repo is not sent to /finish. Such a registry still refuses, loop or none, by guest_refusal(): whose repo it is
cannot be told.

What GitHub and origin are asked, last, once the loop said yes: for `create`, which repository gh would open it on and
that one's default branch (`gh repo view`, gh's own reading of the remotes), and what origin's branch holds; for
`ready`, the pull request itself, its text included, for the log's hash; for both, what origin's main holds."""
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess

import core_path

core_path.require()
import common  # noqa: E402

JUDGE_S = 30   # seconds the loop's judge, git or gh may take to answer
NO_LOOP = "no review loop exists here (wharf-runs is not installed), so nothing vouches for this publication"
INLINE = "a body comes from --body-file or --fill alone, so that the text reviewed is the text posted"
UNSEEN = "the text would be finished in a browser or an editor, after its review"
PUSH = "push that commit, then run this again"
AHEAD = ("the pushed branch has commits that this one does not, and git refuses a plain push. Fetch and read them: another's are to be "
         "taken in, a change no loop read; an earlier version of this work is its author's to overwrite, by hand")
ONTO = "the pull request goes onto %s, and the loop read the change against %s: its base is %s"
NOTHING = "that publishes nothing: run gh itself"
# the flags of each verb, gh 2.108.0's: {long: (short, takes a value)}
FLAGS = {
    "create": {"assignee": ("a", True), "attach": ("", True), "base": ("B", True), "body": ("b", True), "body-file": ("F", True),
               "draft": ("d", False), "dry-run": ("", False), "editor": ("e", False), "fill": ("f", False),
               "fill-first": ("", False), "fill-verbose": ("", False), "head": ("H", True), "help": ("h", False),
               "label": ("l", True), "milestone": ("m", True), "no-maintainer-edit": ("", False), "project": ("p", True),
               "recover": ("", True), "repo": ("R", True), "reviewer": ("r", True), "template": ("T", True),
               "title": ("t", True), "web": ("w", False)},
    "ready": {"help": ("h", False), "repo": ("R", True), "undo": ("", False)}}
REFUSED = {"body": INLINE, "template": INLINE, "recover": INLINE, "attach": INLINE, "web": UNSEEN, "editor": UNSEEN,
           "dry-run": NOTHING, "help": NOTHING, "undo": NOTHING}
MANY = ("assignee", "label", "project", "reviewer")   # may be given again
FILLS = ("fill", "fill-first", "fill-verbose")
VERBS = {"create": "create", "new": "create", "ready": "ready"}   # `new` is gh's own alias
PASSES = ("draft", "dry-run", "help", "undo")   # with one of them on, a call hands nothing over
# owner/name of an address on GitHub itself, as wharf-runs' review_loop.GITHUB_RE reads it for `ours`: any case, a port, ssh over
# 443, and no mirror whose path holds the same words
GITHUB_RE = re.compile(r"(?:(?:https?|git|(?:git\+)?ssh)://(?:[^/@\s]*@)?(?:www\.|ssh\.)?github\.com\.?(?::\d+)?/"
                       r"|(?:[^/@\s]+@)?(?:ssh\.)?github\.com\.?:/?)([^/\s]+/[^/\s]+?)(?:\.git)?/?", re.I)
# how git ends a failure over ssh, after the line that names the cause
ADVICE = ("Please make sure you have the correct access rights", "and the repository exists.")
NO_READ = "fatal: Could not read from remote repository."
PULL_RE = re.compile(r"(https?://[^/]+/[^/]+/[^/]+)/pull/\d+/?")
OUR_FILES = ("docs/blueprints/", "docs/handoff/", ".github/ci/line")   # what no other team's repo is handed
OUR_PATH = "/Users/[^/ ]+/projects/"   # read by git's -G and by re alike

# why: the refusal, None where gh may run; note: what to tell whoever runs it; tip, base: what was judged; text: the hash;
# words, body: gh's words with a body file's name made `-` and the head named, and the bytes for its stdin: what was hashed is
# what is posted; branch: the one judged
Verdict = collections.namedtuple("Verdict", "why note tip base text words body branch", defaults=(None,) * 7)
# why: that no loop vouches for the tip, None on a yes; base: the ref the loop read against; main: that branch's own name
Loop = collections.namedtuple("Loop", "why top branch tip base main")


class Refused(Exception):
    """Why gh does not run: one line."""


def named(folder: str) -> str:
    """FOLDER's whole path; where the process's own folder is gone, the path its shell knew it by."""
    try:
        return os.path.abspath(folder)
    except OSError:
        return os.path.join(os.environ.get("PWD", ""), folder)


def run(cmd: list, folder: "str | None" = None, drop: tuple = ()) -> tuple:
    """CMD's (exit code, stdout, stderr) in FOLDER, each byte kept: a path may end in a carriage return. Refused where it does
    not start or passes JUDGE_S: it is killed and not waited for, since a process stuck on a dead mount does not end. DROP: names of
    the environment it does not get."""
    env = {k: v for k, v in os.environ.items() if k not in ("CLICOLOR_FORCE", "GH_FORCE_TTY", *drop)}   # gh colours its JSON under them
    env.update(GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0", NO_COLOR="1")
    try:
        p = subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        raise Refused("%s does not start (%s)" % (os.path.basename(cmd[0]), e.strerror)) from e
    try:
        out, err = p.communicate(timeout=JUDGE_S)
    except subprocess.TimeoutExpired:
        p.kill()
        what = "git in " + named(cmd[2]) if cmd[1] == "-C" else " ".join(os.path.basename(w) for w in cmd[:2])
        raise Refused("%s gave no answer in %d seconds" % (what, JUDGE_S)) from None
    return p.returncode, out.decode("utf-8", "surrogateescape"), err.decode("utf-8", "surrogateescape")


def git(folder: str, *args: str) -> "str | None":   # cq: git-wrapper run() bounds it by JUDGE_S and refuses past that
    """git's answer on FOLDER, one line's end off it; None where it fails."""
    rc, out, _ = run(["git", "-C", folder, *args])
    return out[:-1] if rc == 0 and out.endswith("\n") else out if rc == 0 else None


def slug(address: object) -> "str | None":
    """The owner/name an address names on GitHub, None for any other."""
    m = GITHUB_RE.fullmatch(address) if isinstance(address, str) else None
    return m and m.group(1)


def origin(folder: str) -> "str | None":
    """origin's address: the first where it has two, which is the one git reads from and gh names."""
    return (git(folder, "config", "--get-all", "remote.origin.url") or "").partition("\n")[0] or None


def branch_at(folder: str) -> "str | None":
    """The branch checked out in FOLDER. Never git's short form, which a tag of the same name makes `heads/<name>`."""
    ref = git(folder, "symbolic-ref", "-q", "HEAD") or ""
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else None


def last(err: str) -> str:
    """ERR's last line that names a cause, the user part of any address in it left out: it may be a token."""
    lines = [x for x in (" ".join(x.split()) for x in err.splitlines()) if x and x not in ADVICE]
    line = ([x for x in lines if x != NO_READ] or lines or ["it said nothing"])[-1]
    return re.sub(r"//\S*@", "//", line)[:200]


def read(verb: str, rest: list) -> tuple:
    """({long: value, or True}, positionals, the words with a body file named `-` and no positional) of a call's words as gh reads them. Refused
    on a word this table does not know and on one whose reading depends on gh's own parser (a cluster, a value glued to a
    short flag)."""
    flags, given, pos, words, kept = FLAGS[verb], {}, [], iter(rest), []
    shorts = {s: long for long, (s, _) in flags.items() if s}
    for w in words:
        kept.append(w)
        if w == "--":
            after = list(words)
            pos += after
        elif not w.startswith("-") or w == "-":
            pos.append(kept.pop())
        else:
            long, eq, val = w[2:].partition("=") if w.startswith("--") else (shorts.get(w[1:], ""), "", "")
            if long not in flags:   # never the word whole: a value may be glued to it
                raise Refused("%s… is no flag `reviewed` reads: give each flag apart, a short one's value as the next word"
                              % re.match(r"--[a-z-]*|-.", w, re.S).group())
            if long in REFUSED:
                raise Refused("--%s: %s" % (long, REFUSED[long]))
            if long in given and long not in MANY:
                raise Refused("--%s is given twice" % long)
            if not flags[long][1]:
                if eq:
                    raise Refused("--%s takes no value" % long)
                val = True
            elif not eq:
                val = next(words, None)
                if val is None:
                    raise Refused("--%s needs a value" % long)
                kept.append(val)
            if long == "body-file":
                kept[-1] = "--body-file=-" if eq else "-"
            given[long] = val
    if len(pos) > (verb == "ready"):
        raise Refused("pr %s takes %s" % (verb, "one pull request" if verb == "ready" else "flags alone"))
    if verb == "create" and "body-file" not in given and not any(f in given for f in FILLS):
        raise Refused("the call names no body: " + INLINE)
    return given, pos, kept


def body(name: str, folder: str) -> bytes:
    """The bytes of a --body-file. A pipe or a device is refused: the text a reviewer read is a file's."""
    path = os.path.join(folder, name)
    whole = os.path.abspath(path)
    if name == "-" or whole.startswith(("/dev/", "/proc/")) and not whole.startswith("/dev/shm/") or not os.path.isfile(path):
        raise Refused("--body-file: %s is no plain file, and the body reviewed is one on disk" % name)
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        raise Refused("--body-file: %s does not read (%s)" % (name, e.strerror)) from e


def shared(folder: str) -> "str | None":
    """The git dir that FOLDER's checkout shares with each worktree of its repository, whatever GIT_DIR a hook set for its own."""
    rc, out, _ = run(["git", "-C", folder, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                     drop=("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE"))
    return out[:-1] if rc == 0 else None


def workflow(top: str) -> bool:
    """Whether the checkout, or its main one, holds a workflow.json."""
    common_dir = shared(top) or ""
    return any(os.path.lexists(os.path.join(d, ".claude", "workflow.json"))
               for d in {top, os.path.dirname(common_dir) if common_dir.endswith("/.git") else top})


def vouched(tool: str, folder: str) -> Loop:
    """What build-review (TOOL) says of the checkout FOLDER is in. Refused where the checkout or the answer does not read,
    and for a workflow repo of ours, whose pull request /finish opens, whatever its loop says."""
    top = git(folder, "rev-parse", "--show-toplevel")
    if not top:
        raise Refused("%s is in no git checkout that reads, so what it would publish is unknown" % named(folder))
    rc, out, err = run([tool, "covers", top, "--handoff", "--json"])
    said = None
    try:
        said = json.loads(out)
        ok, why, tip, base, ours = (said[k] for k in ("covered", "why", "tip", "base", "ours"))
    except (ValueError, KeyError, TypeError, RecursionError):
        ok = why = tip = base = ours = None
        if isinstance(said, dict) and "covered" in said and "ours" not in said:
            raise Refused("%s: wharf-runs is older than wharf here and does not say whose repository this is: update it" % top) from None
    if [type(x) for x in (ok, why, base, ours)] != [bool, str, str, bool] or rc != (0 if ok else 1) or ok and not tip:
        raise Refused("%s: build-review could not tell whether a review loop vouches for it (exit %d: %s)" % (top, rc, last(err)))
    if ours and workflow(top):
        raise Refused("%s is a workflow repo of ours: /finish reviews what no loop did, opens the pull request and readies it" % top)
    if not ok:
        why = "%s: no review loop vouches for what HEAD holds (%s). Run `%s prompt %s`, follow the text it prints, then run this again" % (
            top, why, shlex.quote(str(tool)), shlex.quote(top))
    elif not origin(top):   # a leftover refs/remotes/origin/main is no address
        names = [x for x in (git(top, "remote") or "").split() if x != "origin"]   # a config may name one with no address
        put = ("set-url origin <url>" if git(top, "config", "--local", "--get-regexp", r"^remote\.origin\.") else   # a leftover key: no add or rename
               "rename %s origin" % (shlex.quote(names[0]) if len(names) == 1 else "<its remote>") if names else "add origin <url>")
        ok, why = False, ("%s: this clone has no address for origin, and a pull request is held to origin's main. Run `git -C %s remote %s`, "
                          "then run this again") % (top, shlex.quote(top), put)
    elif not base.startswith("origin/"):
        ok, why = False, ("%s: the loop read the change against this clone's own %s, which may hold what origin's does not. Run `%s`, "
                          "then run this again") % (top, base, fetching(top, base))
    return Loop(None if ok else why, top, branch_at(top), tip, base,
                base[len("origin/"):] if base.startswith("origin/") else base)


def fetching(top: str, main: str) -> str:
    """The command that brings origin's MAIN into the checkout TOP."""
    return "git -C %s fetch origin %s" % (shlex.quote(top), shlex.quote("+refs/heads/%s:refs/remotes/origin/%s" % (main, main)))


def readdress(top: str, when: str, how: str, url: str) -> str:
    """The hint that gives the checkout TOP's origin another address."""
    return " (if origin%s, give it %s: git -C %s remote set-url origin %s)" % (when, how, shlex.quote(top), url)


def alias(top: str) -> str:
    """The hint where origin's address does not read as GitHub's."""
    return readdress(top, " is an ssh alias or a short form of a GitHub address", "whole", "https://github.com/<owner>/<name>.git")


def asked(what: str, folder: str, *args: str) -> dict:
    """gh's JSON answer to ARGS, an object. Refused, naming WHAT was asked, where there is none."""
    rc, out, err = run(["gh", *args], folder)
    try:
        said = json.loads(out) if rc == 0 else None
    except (ValueError, RecursionError):
        said = None
    if not isinstance(said, dict):
        raise Refused("GitHub did not say %s: %s" % (what, last(err)))
    return said


def held_to(loop: Loop, repo: object, base: object, head: object, whose: str, default: bool = False, way: str = PUSH) -> None:
    """Refuse a pull request on another repository than origin's, onto another branch than the main the loop read (DEFAULT:
    nobody named it, GitHub's own default is meant), or whose head is not the commit it vouches for (WAY: what to do then)."""
    ours, theirs, main = slug(origin(loop.top)), slug(repo), loop.main
    if not ours or not theirs or theirs.lower() != ours.lower():
        raise Refused("the pull request would be %s's and origin is %s: a loop reads the change against origin's %s alone%s" % (
            theirs or "an unread repository", ours or "no repository of GitHub's", main,
            readdress(loop.top, "'s address is an old one", "the new", "<url>") if ours and theirs else
            alias(loop.top) if not ours else ""))
    if base != main and base and default:   # never "its base is main": onto their release branch, it may be
        raise Refused("this repository's default branch is %s, and the loop read the change against %s: a pull request onto %s is not "
                      "opened here" % (base, loop.base, base))
    if base != main:
        raise Refused(ONTO % (base or "a branch GitHub did not name", loop.base, main))
    if head != loop.tip:
        raise Refused("%s holds %s, and the loop vouches for %s at HEAD: %s" % (whose, str(head or "nothing")[:9], loop.tip[:9], way))


def on_origin(loop: Loop, *names: str) -> dict:
    """{branch: commit} of those of NAMES that origin holds, as it says now."""
    whole = ["refs/heads/" + x for x in names]
    rc, out, err = run(["git", "-C", loop.top, "ls-remote", "origin", *whole])
    if rc:
        raise Refused("origin did not say what %s holds: %s" % (names[0], last(err)))
    return {ref[len("refs/heads/"):]: sha for sha, _, ref in (x.partition("\t") for x in out.splitlines()) if ref in whole}


def grounded(loop: Loop, main: "str | None") -> None:
    """Refuse where MAIN, the commit origin's main is at, is not seen to hold the one the loop's change starts from (origin's was
    rewound, or has moved and is not fetched): the pull request could show commits no loop read."""
    start = git(loop.top, "merge-base", loop.base, loop.tip)
    if not start or not main or run(["git", "-C", loop.top, "merge-base", "--is-ancestor", start, main])[0]:
        raise Refused("origin's %s is at %s, and this clone does not see that it holds %s, where the change the loop read starts. Run `%s`, "
                      "then run this again" % (loop.main, str(main or "nothing")[:9], str(start or "the commit")[:9], fetching(loop.top, loop.main)))


def apart(loop: Loop, held: object) -> bool:
    """Whether HELD, the commit pushed, is not seen to be in the tip: the branch was rewritten since, or another's work is on it.
    No forced push is printed for either: git cannot tell them apart, and one over another's work drops it."""
    return bool(held) and run(["git", "-C", loop.top, "merge-base", "--is-ancestor", str(held), loop.tip])[0] != 0


def way_to(loop: Loop, held: "str | None") -> str:
    """What puts the vouched commit on origin's branch, which holds HELD: the push, printed whole. No push where git takes one to
    another repository, nor where HELD is not in the tip (apart()). Words are added where the first is not known, or where this
    clone pushes the branch elsewhere."""
    branch, ours = str(loop.branch), (slug(origin(loop.top)) or "").lower()
    ref = "refs/heads/" + branch   # whole, as a tag may share the name
    key, urls = "remote.origin.pushurl", [x for x in (git(loop.top, "config", "--get-all", "remote.origin.pushurl") or "").split("\n") if x]
    pushes = [slug(x) for x in urls]
    read, put = (git(loop.top, "remote", "get-url", *way, "origin") for way in ((), ("--push",)))
    if not urls and put != read:   # git rewrites the address for a push alone; it is not printed, as it may hold a token
        key, pushes = "a url.….pushInsteadOf", [slug(put)]
    known = ours in [(x or "").lower() for x in pushes]
    if pushes and None not in pushes and not known:
        return ("a push to origin goes to %s (%s), and a head on another repository than the one origin is read "
                "from is not opened here" % (" and ".join(map(str, pushes)), key))
    if apart(loop, held):
        return AHEAD
    # HEAD is this branch in this checkout alone; checkpoint lets an agent push no other source, to no branch but a claude/ one
    way = "run `git -C %s push origin %s`%s, then run this again" % (
        shlex.quote(loop.top), shlex.quote("HEAD:" + ref), "" if re.fullmatch(r"claude/[A-Za-z0-9_./-]+", branch) else
        " (the user's to run: an agent's push of a branch not named claude/… is refused)")
    if None in pushes and not known:   # an ssh alias, which may be the same repository's
        way += " (a push goes by %s: where that is another repository, a head there is not opened here)" % key
    keys = [(k, git(loop.top, "config", "--get", k)) for k in ("branch.%s.pushRemote" % branch, "remote.pushDefault", "branch.%s.remote" % branch)]
    key, remote = next((x for x in keys if x[1] is not None), ("", None))   # git pushes to the first one set
    if remote not in (None, "origin", "."):
        way += " (%s is %s: a head there is not opened here)" % (key, remote if re.fullmatch(r"[\w.-]+", str(remote)) else "an address")
    return way


def ruled_out(given: dict, loop: Loop) -> None:
    """Refuse a new pull request that this checkout and the call's own words rule out, GitHub not asked and whatever the loop says."""
    branch, base = loop.branch, given.get("base")
    if not branch:
        raise Refused("HEAD is on no branch, and a pull request is a branch's")
    if branch == loop.main:
        raise Refused("the work is on %s itself, and a pull request comes from a branch of its own: `git -C %s switch -c <name>`, "
                      "run the loop there (its record is a branch's), push, then run this again" % (branch, shlex.quote(loop.top)))
    if given.get("head", branch) != branch:
        raise Refused("--head names another branch than %s, the one checked out here" % branch)
    if base and base != loop.main:
        raise Refused(ONTO % (base, loop.base, loop.main))


def created(given: dict, loop: Loop, folder: str) -> tuple:
    """Hold a new pull request to LOOP; (its text's hash, the body file's bytes or None). Its head is this branch on origin, which
    judge() names to gh where the call does not: told none, gh picks one by the remotes, the push settings and the branch then
    checked out."""
    branch, base, fills = loop.branch, given.get("base"), any(f in given for f in FILLS)
    commits, title, posted = "", given.get("title", ""), None
    if fills:
        tagged = git(loop.top, "rev-parse", "-q", "--verify", "refs/tags/%s^{commit}" % branch)
        if tagged not in (None, loop.tip):
            raise Refused("a tag is named %s too, and gh would take the text from its commits: give --title and --body-file, no --fill" % branch)
        commits = git(loop.top, "-c", "log.showSignature=false", "log", "--format=%B", "%s..%s" % (loop.base, loop.tip))   # as gh reads them
        if commits is None:
            raise Refused("git does not read this branch's commits, whose text --fill takes")
    if "body-file" in given:
        text = posted = body(given["body-file"], folder)
        title = title or commits
    else:
        text = commits.encode("utf-8", "surrogateescape")
    named = given.get("repo") or os.environ.get("GH_REPO")   # `repo view` reads neither
    said = asked("which repository this goes to", folder, "repo", "view", *([named] if named else []), "--json", "url,defaultBranchRef")
    default = said.get("defaultBranchRef")
    base = base or git(loop.top, "config", "--get", "branch.%s.gh-merge-base" % branch)
    unnamed = not base
    if unnamed:
        base = default.get("name") if isinstance(default, dict) else None
    heads = on_origin(loop, branch, loop.main)
    held_to(loop, said.get("url"), base, heads.get(branch), "origin's " + branch, unnamed,
            way_to(loop, heads.get(branch)) if heads.get(branch) != loop.tip else "")
    grounded(loop, heads.get(loop.main))
    if fills and git(loop.top, "rev-parse", "-q", "--verify", "refs/heads/" + branch) != loop.tip:   # gh reads the commits' text itself, now
        raise Refused("%s moved while GitHub was asked, and --fill would take a text no loop read: run this again" % branch)
    return digest(title, text), posted


def readied(given: dict, pos: list, loop: Loop, folder: str) -> tuple:
    """Hold the pull request a `ready` names to LOOP; (its text's hash, its address, its branch)."""
    said = asked("which pull request this is", folder, "pr", "view", "--json", "url,headRefName,headRefOid,baseRefName,title,body",
                 *(["--repo", given["repo"]] if "repo" in given else []), *(["--", *pos] if pos else []))
    url = PULL_RE.fullmatch(str(said.get("url")))
    held_to(loop, url and url.group(1), said.get("baseRefName"), said.get("headRefOid"), "the pull request",
            way=(AHEAD if apart(loop, said.get("headRefOid")) else PUSH) if said.get("headRefName") == loop.branch else "it is %s's, and %s is checked out here" % (
                said.get("headRefName") or "another branch", loop.branch or "no branch"))
    grounded(loop, on_origin(loop, loop.main).get(loop.main))
    return digest(str(said.get("title") or ""), str(said.get("body") or "").encode("utf-8", "surrogatepass")), str(said["url"]), said.get("headRefName")


def digest(title: str, text: bytes) -> str:
    return hashlib.sha256(title.encode("utf-8", "surrogatepass") + b"\n\n" + text).hexdigest()


def guest_diff(top: str, base: "str | None", tip: str = "HEAD") -> "str | None":
    """What of ours TIP adds over BASE that another team's repo is not handed, its files named: a plan, a brief, our CI
    line, a path on our machines. None where it adds none."""
    def diff(*args: str) -> str:
        rc, out, err = run(["git", "-C", top, "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv", "--no-color",
                            "--no-renames", "--text", *args])   # --text: a file marked -diff is read too
        if rc:
            raise Refused("changes what does not read here: %s" % last(err))
        return out
    if not base:
        return "has no base to read its change against"
    span = "%s...%s" % (base, tip)
    try:
        ours = [f for f in diff("--name-only", "-z", "--diff-filter=A", span).split("\0") if f.startswith(OUR_FILES[:2]) or f == OUR_FILES[2]]
        for f in filter(None, diff("--name-only", "-z", "-G" + OUR_PATH, span).split("\0")):   # -G: a removed line counts too
            hunks = diff("-U0", span, "--", f).partition("\n@@ ")[2]
            if any(x.startswith("+") and re.search(OUR_PATH, x) for x in hunks.split("\n")):
                ours.append(f + " (a path under /Users/<name>/projects/)")
    except Refused as e:
        return str(e)
    return "adds files of ours: " + ", ".join(dict.fromkeys(ours)) if ours else None


def guest_refusal(top: "str | None", base: "str | None", tip: str = "HEAD", *named: "str | None") -> "str | None":
    """Refuse a pull request to another team's repo (NAMED, GH_REPO's or origin's) that hands it files of ours; its slug where
    it hands none, None for any other repo."""
    if not hasattr(common, "merge_theirs"):   # an older core
        return None
    guest, why = common.merge_theirs(*named, os.environ.get("GH_REPO"), repo=top)
    if guest:
        why = guest_diff(top, base, tip) if top else "is in no checkout here to read"
    if why:
        raise Refused("%s is another team's repo, and this branch %s" % (guest, why) if guest else why)
    return guest


def unlooped(verb: "str | None", words: list, folder: str) -> None:
    """guest_refusal for a call no loop is asked about (no wharf-runs here): gh's words name the repository, base and head. A
    pull request readied must hold the HEAD that was read."""
    top, said = git(folder, "rev-parse", "--show-toplevel"), {}
    if "--undo" in words:
        return
    for i, w in enumerate(words):
        for long, short in (("--repo", "-R"), ("--base", "-B"), ("--head", "-H")):
            if w in (long, short):
                said[long] = "".join(words[i + 1:i + 2])
            elif w.startswith((long + "=", short)):
                said[long] = w.partition("=")[2] if w.startswith(long) else w[2:].lstrip("=")
    named = [said.get("--repo") or "", *(m.group(1) for m in map(PULL_RE.fullmatch, words) if m)]
    base = None
    if top:
        ref = git(top, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
        bases = ["origin/" + said["--base"], said["--base"]] if said.get("--base") else [ref, "origin/main", "origin/master", "main", "master"]
        head = said.get("--head", "").rpartition(":")[2]
        base, tip = (next((r for r in refs if r and git(top, "rev-parse", "-q", "--verify", r + "^{commit}")), None)
                     for refs in (bases, [head, "origin/" + head] if head else ["HEAD"]))
        head = tip or head   # a name that is no commit here: a guest's diff does not read, and refuses
    guest = guest_refusal(top, base, top and head or "HEAD", *named)
    if guest and verb == "ready":
        held = asked("which commit the pull request holds", folder, "pr", "view", *words, "--json", "headRefOid").get("headRefOid")
        if held != git(folder, "rev-parse", "HEAD"):
            raise Refused("the pull request holds %s, not the HEAD that was read here: stand on its branch and push first" % str(held)[:9])


def judge(words: list, folder: str = ".") -> Verdict:
    """The Verdict on `gh WORDS` run in FOLDER."""
    try:
        verb = VERBS.get(words[1]) if len(words) > 1 and words[0] == "pr" else None
        if not verb:
            raise Refused("it runs `gh pr create` and `gh pr ready`, their flags after the verb, and no other call")
        tool = asking(folder)
        if not tool:
            unlooped(verb, words[2:], folder)
            return Verdict(None, NO_LOOP, git(folder, "rev-parse", "HEAD"), words=list(words))
        loop, bad = vouched(tool, folder), None
        try:
            given, pos, kept = read(verb, words[2:])
            if verb == "create":
                ruled_out(given, loop)
        except Refused as e:
            bad = str(e)
        if loop.why or bad:   # both, so that a loop is not run for a call that is refused after it
            raise Refused(". And ".join(filter(None, (loop.why, bad))))
        guest_refusal(loop.top, loop.base, loop.tip)
        if verb == "create":
            (text, posted), branch = created(given, loop, folder), loop.branch
            judged = [] if "head" in given else ["--head=" + str(branch)]
        else:   # by its address, whatever the call named it by: gh would look a branch up again, or ask what is checked out by then
            text, address, branch = readied(given, pos, loop, folder)
            judged, posted = [address], None
        return Verdict(None, None, loop.tip, loop.base, text, [*words[:2], *judged, *kept], posted, branch)   # first: a call may end in `--`
    except Refused as e:
        return Verdict(str(e))


def hands_over(words: list) -> "str | None":
    """`create` or `ready` where `gh WORDS` hands a pull request over, else None: a draft, `--dry-run`, `--help`, `--undo` and every
    other call. For checkpoint's redirect, which reads a command's text: where read() refuses what it does not know, this takes
    the words as gh's flag library does (joined short flags, a glued value, `--draft=false`, the last of a flag given twice), a
    flag before the verb too."""
    skip, plain = False, []
    for w in words:
        if skip or w.startswith("-"):
            skip = not skip and w in ("-R", "--repo")
        else:
            plain.append(w)
    verb = VERBS.get(plain[1]) if len(plain) > 1 and plain[0] == "pr" else None
    if not verb:
        return None
    flags, on, rest = FLAGS[verb], {}, iter(words)
    shorts = {s: long for long, (s, _) in flags.items() if s}
    for w in rest:
        if w == "--":
            break
        if verb == "create" and w.startswith("$"):   # it takes no argument, so this holds flags no text shows
            return None
        long, eq, val = w[2:].partition("=") if w.startswith("--") else ("", "", "")
        cluster = w[1:] if w.startswith("-") and not w.startswith("--") else ""
        while cluster and not long:
            name, cluster = shorts.get(cluster[0], ""), cluster[1:]
            if flags.get(name, ("", False))[1] or cluster.startswith("="):   # the rest is its value
                long, eq, val = name, cluster[:1], cluster[1:]
            else:
                on[name] = True
        if flags.get(long, ("", False))[1]:
            if not eq:
                next(rest, None)
        else:
            on[long] = not eq or val.lower() not in ("0", "f", "false")
    return None if any(on.get(x) for x in PASSES) else verb


def unattended() -> "str | None":
    """What marks this run as one nobody watches, else None. aurora's weekly-run marks its sections by WEEKLY_RUN alone, and a
    bare `claude -p` carries no marker of ours but Claude Code's own."""
    env = os.environ
    return common.unattended_caller() or next((x for x in ("WEEKLY_RUN", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS") if env.get(x)), None) or (
        "CLAUDE_CODE_SESSION_ATTENDED=0" if env.get("CLAUDE_CODE_SESSION_ATTENDED") == "0" else None)


def asking(folder: str) -> "str | None":
    """build-review's path, None with no wharf-runs for FOLDER. Refused in a run marked unattended: its launcher judges it, and its pull
    request is not its own to hand over."""
    who = unattended()
    if who:
        raise Refused("this run is unattended (%s): its launcher hands its work over" % who)
    tool = common.tool("build-review")
    if not tool and recorded(folder):
        raise Refused("wharf-runs is installed, or may be (Claude Code's plugin list does not read), and its build-review is not found, "
                      "so whether a loop vouches for this is unknown: install wharf-runs again, at user scope where it is one project's "
                      "and this runs outside that project's folder")
    return str(tool) if tool else None


def recorded(folder: str) -> bool:
    """Whether wharf-runs is recorded as installed here or for FOLDER's checkout, or the list that would say so does not read. The
    core reads a project's plugin by the process's own folder, which a worktree beside the project, or --check's DIR, is not in. A
    project whose folder is gone counts by its path alone."""
    if common.module_path("wharf-runs") or any(name == "wharf-runs" for name, _ in common._installed_roots()):
        return True
    listed = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "plugins" / "installed_plugins.json"
    try:
        said = json.loads(listed.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, ValueError, RecursionError):
        return True
    if not isinstance(said, dict) or not isinstance(said.get("plugins", {}), dict):
        return True
    rows = said.get("plugins", {}).get("wharf-runs@regatta")
    if rows is not None and not isinstance(rows, list):
        return True
    homes = [r.get("projectPath") for r in rows or [] if isinstance(r, dict)]
    if not all(isinstance(h, str) and h for h in homes):   # no one project's (scope user or managed): it counts everywhere
        return True
    try:
        if any(b"\0" in os.fsencode(h) for h in homes):
            return True
    except ValueError:   # a path no folder can have, so the list does not read
        return True
    repo = shared(folder) if homes else None
    at = [os.path.realpath(d) + os.sep for d in (named(folder), repo) if d]   # the shared git dir stands in the main checkout
    return any(d.startswith(os.path.realpath(h).rstrip(os.sep) + os.sep) for h in homes for d in at) or bool(
        repo and any(shared(h) == repo for h in homes))


def refusal(words: list, folder: str = ".") -> "str | None":
    """Why `gh WORDS` may not run in FOLDER, or None: then judge()'s words may, not WORDS, which can leave the head to gh."""
    return judge(words, folder).why


def check(folder: str = ".") -> Verdict:
    """The Verdict on the checkout alone, with no call and no read of GitHub."""
    try:
        tool = asking(folder)
        if not tool:
            unlooped(None, [], folder)
            return Verdict(None, NO_LOOP)
        loop = vouched(tool, folder)
        why = loop.why or (None if slug(origin(loop.top)) else "%s: origin is no repository of GitHub's%s" % (loop.top, alias(loop.top)))
        if not why:
            guest_refusal(loop.top, loop.base, loop.tip)
        return Verdict(why, None, loop.tip, loop.base)
    except Refused as e:
        return Verdict(str(e))
