"""A scope's baseline on its records home (evolve-any-node S5); stdlib, Python 3.9.

`evolve record` commits the pass's opening manifest beside its receipt, `evolve/<day>-manifest.json`, and any berth of
the scope takes the newest one a complete receipt names by evolve's `file_sha`, of those that ran under its
own texts. The file is committed for good, so it names no host and no repository: each key is a hash, and `why` stays beside the local copy.
"""
import hashlib
import json
import os
import re
import subprocess
import time

import common

ASK_BOUND = 90      # seconds for a list of an origin's branches
FETCH_BOUND = 300   # for one repo's fetch, which a clone far behind needs
FETCH_ALL = 600     # and for a scope's repos together: past it the rest are unfetched, a change
REF_KEY = re.compile(r"[0-9a-f]{16}:(?:origin|local:[0-9a-f]{16})")
MANIFEST = "-manifest.json"
LOOK_BACK = 90      # recorded passes looked through on a main for one under this berth's texts: past it a full pass
SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")


def mark(kind, word):
    return hashlib.sha256(("%s:%s" % (kind, word)).encode("utf-8", "surrogateescape")).hexdigest()[:16]


def berth_of(home):
    """This berth's key in a manifest: a hash of the host word the core hands the records home, its own form, since two
    hosts may share the plain one. None where it cannot be told."""
    try:
        return mark("berth", getattr(common, "own_word", lambda _top: common.host_name())(home)) if home else None
    except (OSError, RuntimeError, ValueError):   # HostWordError is a RuntimeError
        return None


def repo_mark(member):
    """The key of a member's heads: the registry's word for it, the same on every host and at any checkout path."""
    return mark("repo", common.repo_key(member))


def path_keyed(refs):
    """Whether a manifest's heads sit under any key but this file's: those of before S5 hashed the checkout's path."""
    return not isinstance(refs, dict) or any(not REF_KEY.fullmatch(str(k)) for k in refs)


# ---- the fetch before a pass ------------------------------------------------------------------------------------

def ask_origin(repo, args, seconds):
    """git's answer from an origin, None where it failed or hung; it never asks at the terminal, nor does its ssh (an askpass
    program this login configured is its own road to a credential, as for keel's git, and SECONDS bounds it). A branch's name need
    not be UTF-8: read with `replace`, so the same name reads the same from an origin and from a clone."""
    env, top = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}, ["git", *(["-C", str(repo)] if repo else [])]
    try:
        own = subprocess.run([*top, "config", "--get", "core.sshCommand"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        if own.returncode and not env.get("GIT_SSH_COMMAND") and not env.get("GIT_SSH"):   # the variable outranks the config
            env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes -o ConnectTimeout=15"
        p = subprocess.Popen([*top, *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True,
                             errors="replace", env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    with p:
        try:
            out = p.communicate(timeout=seconds)[0]
        except subprocess.TimeoutExpired:
            p.terminate()   # not a kill at once: git takes its ref locks away on a TERM
            try:
                p.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
            return None
    return out if p.returncode == 0 else None


def listed(said):
    """{branch: commit} of an ls-remote answer."""
    rows = [line.split("\t", 1) for line in said.split("\n") if "\t" in line]   # splitlines() cuts at a U+2028 a name may hold
    return {ref[len("refs/heads/"):]: sha for sha, ref in rows if ref.startswith("refs/heads/")}


def addresses(member, reg):
    """Where the registry says MEMBER's origin is: its `github` slug over https, then over ssh. [] with no slug."""
    spec = ((reg or {}).get("repos") or {}).get(common.repo_key(member))
    slug = spec.get("github") if isinstance(spec, dict) else None
    if not isinstance(slug, str) or not SLUG.fullmatch(slug.strip()):
        return []
    return [form % slug.strip() for form in ("https://github.com/%s.git", "ssh://git@github.com/%s.git")]


def fetch(scope, fenced_by, git):
    """Fetch each repo this berth holds for SCOPE, its records home too, and ask an off-yard member's origin at the
    registry's address. Leaves scope.heard: {path: {branch: commit}}, None where the origin did not answer; a repo with
    no origin is not in it. Leaves scope.unfetched, why a pass over it is not quiet: [] where every origin answered."""
    scope.heard, homeless, late, end = {}, [], set(), time.monotonic() + FETCH_ALL

    def ask(repo, *args, bound=ASK_BOUND, of=None):
        left = end - time.monotonic()
        said = ask_origin(repo, args, min(bound, left)) if left > 15 else None   # none begun that the budget would cut at once
        if said is None and (left <= 15 or time.monotonic() >= end - 1):
            late.add(of or repo)
        return said
    for repo in dict.fromkeys(str(p) for p in [scope.records_home, *scope.members] if p is not None):
        if fenced_by(repo):
            continue
        if any(str(m) == repo for m in scope.off_yard):
            urls = addresses(repo, scope.reg)
            homeless += [] if urls else [common.repo_key(repo)]
            said = next((s for s in (ask(None, "ls-remote", url, "refs/heads/*", of=repo) for url in urls) if s is not None), None)
            scope.heard[repo] = None if said is None else listed(said)
        elif os.path.isdir(repo) and git(repo, "config", "--get", "remote.origin.url").returncode == 0:
            scope.heard[repo] = None
            for prune in ((), ("--prune",)):   # the second, as tend fetches: a branch gone stale may stand in a new one's way
                began = time.monotonic()
                said = ask(repo, "ls-remote", "origin", "refs/heads/*")
                if said is not None and ask(repo, "fetch", "-q", "--no-tags", "--no-recurse-submodules", *prune, "origin",
                                            "+refs/heads/*:refs/remotes/origin/*", bound=FETCH_BOUND) is not None:
                    scope.heard[repo] = listed(said)
                    break
                if time.monotonic() - began >= ASK_BOUND:   # slow, not refused: the same transfer again is no help
                    break
    late &= {k for k, v in scope.heard.items() if v is None}
    silent = sum(1 for v in scope.heard.values() if v is None) - len(homeless) - len(late)
    scope.unfetched = (["%d of its repos not fetched: an origin did not answer" % silent] if silent else []) + (
        ["%d of its repos not fetched: the %d s for all of them ran out" % (len(late), FETCH_ALL)] if late else []) + (
        ["no `github` address in the registry for a repo not cloned here: " + ", ".join(sorted(homeless))] if homeless else [])


# ---- the heads a manifest records ---------------------------------------------------------------------------------

def commits(value):
    """Whether VALUE is a list of commit ids: it came off a branch, and git takes any other word as an option."""
    return isinstance(value, list) and all(isinstance(h, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", h) for h in value)


def origin_heads(scope, member):
    """The commits of origin's branches as this berth holds them: those the fetch heard are still there, or, with no
    fetch in this run, as last fetched. None where they cannot be read, or the origin did not answer."""
    heard = scope.heard.get(str(member), {}) if scope.heard is not None else {}
    if heard is None:
        return None
    said = ask_origin(member, ["for-each-ref", "--format=%(objectname) %(refname)", "refs/remotes/origin"], ASK_BOUND)
    if said is None:
        return None
    rows = [line.split(" ", 1) for line in said.split("\n") if line]
    asked = scope.heard is not None and str(member) in scope.heard
    names = {ref[len("refs/remotes/origin/"):]: sha for sha, ref in rows if ref != "refs/remotes/origin/HEAD"}
    return sorted({sha for name, sha in names.items() if not asked or name in heard})


def unseen(member, heads, seen, at_home, git):
    """Whether HEADS bring a commit SEEN does not reach. AT_HOME: the pass's own records alone are none."""
    new = [h for h in heads if h not in seen]
    if not new:
        return False
    outside = (":!dreams/", ":!evolve/") if at_home else ()
    # a baseline head since pruned is skipped: what only it reached reads as new
    r = git(member, "rev-list", "--ignore-missing", "--max-count=1", *new, "--not", *sorted(seen), "--", ".", *outside)
    return bool(r.returncode or r.stdout.strip())


def scope_refs(scope, fenced_by, base, git):
    """Leaves scope.refs, each member's heads, and scope.git_changed: whether one holds a commit BASE's pass had not
    seen. Origin's heads are one key for every berth and a berth's local heads its own; what another berth recorded rides
    on, so its unlanded branch wakes that berth once and no other ever. What cannot be read is a change where BASE has
    heads of it, and the heads known ride on."""
    refs = (base or {}).get("refs")
    refs = refs if isinstance(refs, dict) else None
    scope.refs, scope.git_changed = {}, bool(base) and (refs is None or scope.berth is None)
    homes = {os.path.realpath(x) for x in (scope.anchor, scope.records_home) if x is not None}
    for member in scope.members:
        if fenced_by(member):
            continue
        key = repo_mark(member)
        origin, mine = key + ":origin", "%s:local:%s" % (key, scope.berth)
        was = {k: v for k, v in (refs or {}).items() if k.startswith(key + ":")}
        if any(v is not None and not commits(v) for v in was.values()):
            scope.git_changed, was = True, {k: v for k, v in was.items() if v is None or commits(v)}
        scope.refs.update({k: v for k, v in was.items() if k not in (origin, mine)})
        seen = {h for v in was.values() for h in v or []}
        away = member in scope.off_yard
        if away or not member.is_dir():
            if mine in was:   # this berth watched it: what it gained here before it left is unseen, once
                scope.git_changed = True
            heard = scope.heard.get(str(member)) if away and scope.heard is not None else None
            if heard is not None:
                scope.refs[origin] = sorted(set(heard.values()))
                changed = origin not in was or bool(set(heard.values()) - seen)   # no clone to ask what a commit holds
            else:
                changed = away and scope.heard is not None
                if origin in was:
                    scope.refs[origin] = was[origin]
            scope.git_changed = scope.git_changed or bool(refs is not None and changed)
            continue
        there = origin_heads(scope, member)
        r = git(member, "for-each-ref", "--format=%(objectname)", "refs/heads")
        here = sorted(set(r.stdout.split())) if r.returncode == 0 else None
        silent = scope.heard is not None and scope.heard.get(str(member), {}) is None
        no_origin = there == [] and bool(was.get(origin)) and git(member, "config", "--get", "remote.origin.url").returncode != 0
        for at, heads in ((origin, None if no_origin else there), (mine, here)):
            if at == mine and scope.berth is None:
                continue
            if heads is not None:
                scope.refs[at] = heads
            elif was.get(at) or at == origin and silent:
                scope.git_changed = scope.git_changed or refs is not None
                if at in was:
                    scope.refs[at] = was[at]
            else:   # no repository to read, a value of its own: a plain folder is a change once and never again
                scope.refs[at] = None
        if refs is None:
            continue
        if origin not in was or here is None and mine not in was:   # a member the baseline does not know
            scope.git_changed = True
        elif unseen(member, sorted({*(there or []), *(here or [])}), seen, os.path.realpath(member) in homes, git):
            scope.git_changed = True


# ---- the committed manifest ---------------------------------------------------------------------------------------

def records_heard(scope):
    """The records branches this run found at the records home's origin; None where it asked none, or got no answer."""
    heard = (scope.heard or {}).get(str(scope.records_home))
    return None if heard is None else sorted(b for b in heard if b.endswith("-scope-pass"))


def records_refs(scope, git, unread=None):
    """The refs of the records home a baseline is read from: ([its mains], [every host's records branches]), origin's where
    there is an origin (those it holds now, when this run asked it, or its pass's opening run did), else the local ones. A
    records PR lands on `main` where the workflow names no other, whatever origin's default is. UNREAD, a list, takes a
    listing that did not finish: no answer is not `none`."""
    home = scope.records_home
    remote = git(home, "config", "--get", "remote.origin.url").returncode == 0
    top = "refs/remotes/origin/" if remote else "refs/heads/"
    mains = [top + x for x in dict.fromkeys(["main"] if scope.vault_records else [common.primary_branch(home), "main"])]
    mains = mains[:1] + [x for x in mains[1:] if git(home, "rev-parse", "-q", "--verify", x + "^{commit}").returncode == 0]
    heard = (records_heard(scope) if scope.heard is not None else scope.opened_on) if remote else None
    said = ask_origin(home, ["for-each-ref", "--format=%(refname)", top + "claude/*/*-scope-pass"], ASK_BOUND)
    if said is None and unread is not None:
        unread.append(top + "claude/*")
    return mains, [x for x in (said or "").split() if heard is None or x[len(top):] in heard]


def apart(hashes, texts, own=False):
    """The files of TEXTS, this berth's {file: hash}, that a pass of HASHES did not run under as they are: a North Star this
    berth has no file of is none, nor, for a pass of its OWN, one that pass had no file of (its record's time tells)."""
    return [k for k, h in texts.items() if hashes.get(k) != h and not (k == "north_star" and (h is None or own and hashes.get(k) is None))]


def committed(scope, texts, read, sha_of, problems, parse_time, now, git):
    """The newest manifest on the records home that a complete receipt names, or None: of those whose pass ran under TEXTS,
    this berth's {file: hash} (apart), and of all only where none did. A pass under
    another profile may have left out what this one reads, so what landed since is not seen here by it.
    READ(ref:path) gives a committed JSON file, SHA_OF an object's file_sha, PROBLEMS a record's schema faults. One whose hash is not the receipt's is
    none, nor one of another scope, with path keys, or cut off ahead of the clock."""
    home, best = scope.records_home, None
    if home is None or not (home / ".git").exists():
        return None
    mains, branches = records_refs(scope, git)
    for ref in [*mains, *branches]:
        r = git(home, "ls-tree", "--name-only", ref, "evolve/")
        days = sorted((m.group(1) for m in (re.fullmatch(r"evolve/(\d{4}-\d{2}-\d{2})" + re.escape(MANIFEST), x)
                                            for x in r.stdout.splitlines()) if m), reverse=True)
        for day in days[:LOOK_BACK]:
            rc, m = read("%s:evolve/%s-receipt.json" % (ref, day)), read("%s:evolve/%s%s" % (ref, day, MANIFEST))
            if not isinstance(rc, dict) or not isinstance(m, dict) or problems("receipt", rc) or problems("manifest", m):
                continue
            cut = parse_time(m["cutoff"])
            if rc["receipt"] != "complete" or rc.get("day") != day or rc["scope"] != scope.label or m["scope"] != scope.label \
                    or rc.get("manifest_sha") != sha_of(m) or path_keyed(m.get("refs")) or cut is None or cut > now:
                continue
            rank = (not apart(m["hashes"], texts), cut)
            if best is None or rank > best[0]:
                best = (rank, m)
            if rank[0] or ref not in mains:   # the days before it are older, and a branch's are its main's
                break
    return best and best[1]


def findings(scope, home, before, have, filed, names, read, git, unread):
    """{day: findings record} of the refs a baseline is read from, for the days before BEFORE: what another berth's pass
    recorded is owed here too. From main every record not in HAVE ({day: record}), and in the place of this checkout's own
    copy (a day in FILED) where the checkout is behind it and has not changed the file; from a records branch the days a
    complete receipt stands beside, and of the branch's own day, held already, the findings that record lacks: a second pass.
    NAMES(ref) lists the files of its `evolve/`, READ(ref:path) gives a committed JSON file."""
    out, (mains, branches) = {}, records_refs(scope, git, unread)
    behind = [git(home, "merge-base", "--is-ancestor", "HEAD", ref).returncode == 0 for ref in mains]
    r = git(home, "--no-optional-locks", "status", "--porcelain", "--untracked-files=all", "--", "evolve/")
    for at, ref in enumerate([*mains, *branches]):
        for name in names(ref):
            day, end, branch = name[:10], name[10:], at >= len(mains)
            if end != ".findings.json" or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or day >= before:
                continue
            held = out.get(day) or have.get(day)
            if held is not None and (not ref.endswith("/%s-scope-pass" % day) if branch else day in out or day not in filed
                                     or not behind[at] or r.returncode or "evolve/" + name in r.stdout):
                continue
            rc = read("%s:evolve/%s-receipt.json" % (ref, day)) if branch else None
            if branch and not (isinstance(rc, dict) and rc.get("receipt") == "complete"):
                continue
            rec = read("%s:evolve/%s" % (ref, name))
            if isinstance(rec, dict):
                out[day] = joined(held, rec) if branch and held is not None else rec
    return out


def joined(held, rec):
    """The findings record HELD with those of REC, another record of its day, whose ids it lacks: HELD's own may be graded."""
    mine, more = ([f for f in r.get("findings") if isinstance(f, dict)] if isinstance(r.get("findings"), list) else [] for r in (held, rec))
    ids = {str(f.get("id")) for f in mine}
    return {**held, "findings": mine + [f for f in more if str(f.get("id")) not in ids]}


def bare(m):
    """Manifest M as it is written: `why` can hold a host's name or a repo's, so it stays in the sidecar."""
    return {k: v for k, v in m.items() if k != "why"}


def canonical_sha(obj):
    """evolve's file_sha of OBJ once written as JSON."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
