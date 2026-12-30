"""landed — has a claude/* branch landed on its repo's origin/<main>: the one reader dispatch-queue's claim
(an entry's `--after`) and helm's dependency check share (dispatch-queue S9, the owner's "add after-landed",
2026-10-28: a ship's next step waits until the previous one has landed, not until it is built).

    s = landed.sighting(repo, branch)         # at enqueue: {"branch", "seen", "work", "fork"} — its tip on origin now
    v, why, new = landed.judge(repo, branch, sightings=[{"sha", "fork"}...], seen=sha, fetch=True)

judge's verdict is one of `landed`, `waiting` (not landed, and it may yet), `gone` (its ref is off origin —
archived or deleted — and nothing proves it landed: it never will by itself) and `unknown` (could not tell: a
fetch failed, a git step failed, no origin). A reader holds on anything but `landed`. NEW is a sighting to keep
(the live tip, with its fork, while main lacks it), or None.

The repos land by rebase-merge only (wharf's `pr`, D9), so a landed tip is never an ancestor of main, and main
moves on over its files at the next landing (the S9 landing review: three landed queue steps read as waiting on
main's current files alone). A proof that held is kept in the repo's common git dir (`claude/after-landed.json`,
road 0, valid while the branch has done nothing past the proved head), so every reader on the Mac — helm's,
which never fetches — reads it. Three roads beside it, each one already the repo's own proof:
  1. content — every path the branch changed since its fork (deletions included) reads, mode and blob, as it
     did at some first-parent commit of origin/<main> after that fork (mode/blob tree entries, over the
     commits that touched those paths, the newest MAX_COMMITS): the branch's work was on main at that commit;
     The brief under `docs/handoff/` is no path of the proof: /finish removes it, so no tip before /finish matches;
  2. `bin/pr merge`'s record — a `<branch> <sha> via #N` line in the common git dir's `launched` (or `landed`)
     file, which it writes for a branch the merged one carried, counted while every known tip is an ancestor of
     <sha> (with none known, every ref gone, the record stands alone, as road 3's PR does) and <sha> held work
     main lacked (its own proof takes "merged" and "no net change", which this refuses);
  3. GitHub's word — a PR from the branch into <main>, merged, none open, its head holding every known tip (the
     branch did nothing after it; the trap of a PR matched by branch name alone), or a known tip that is no
     descendant of the head and was committed before the merge (a copy from before /finish rewrote it). Asked
     when fetching, by helm at most once per GH_RECHECK per branch, and by the queue's sweep at most once per its
     SWEEP_GH_RECHECK per branch and clone (its own stamp, `gh_sweep_checked`), a failed ask included; a GitHub
     that does not answer, or that a cached reader did not ask this time, is `unknown`, never `gone`.
A road-1 proof from one candidate is refused while the live or local tip descends from it with work beyond it
(the branch pushed again after landing: the successor would start without that work; the third review).
Every refusal of AGENTS.md's trap on vacuous landing proofs is kept: no road takes "no net change" (a branch with
no path changed since its fork proves nothing), or a tip that is an ancestor of main with no fork recorded before
it got there (a branch never written to, or reset onto main, reads the same as a merged one), or a gone ref by
itself, or a fork that is not on main (dispatch's `git branch … origin/<branch>` records a creation at the
branch's own work tip), or a tip with nothing of its own against the main it holds. A sighting's fork is read against main as ls-remote served it in the same call as the branch, so a branch
reset onto a newer main than an earlier fetch is never recorded as work. A git step that fails (a timeout, a
fork failure) is `unknown`, never a "no" another test then reads as proof.

The tips judged: origin's (live), the local branch, sync's `refs/archive/…` copies, and the sightings; roads
0, 2 and 3 hold every one of them that is here, and a proof by road 2 or 3 while a recorded sighting is not here
reads `unknown` (with every ref gone, a PR or a record matched by name alone proved work it never held; the third
review); with no proof, such a branch reads `gone` as before. A judge that fetches, and is no probe, first asks origin
for a recorded tip that is not here by its full sha (fetch_tips), so `unknown` is left for one origin does not give.
A git step that fails on one candidate skips that candidate, and the verdict is `unknown` only when no road
proves it. `fetch` False reads origin/<main> and origin/<branch> as the repo last fetched them and fetches no
PR head; with `github="cached"` (helm's state()) it may still ask GitHub's API, at most once per GH_RECHECK
per branch, which errs on the holding side. No core or no wharf: roads 1 and 2 by this
file's own git, road 3 not asked. Python 3.9, stdlib.
"""
import json
import os
import re
import select
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
GIT_TIMEOUT = 60
MAX_COMMITS = 300   # main's first-parent commits that touched the branch's paths, newest first, read for road 1
SCAN_CACHE_WRITE = True   # read-only callers bypass persistent content memos, including directory creation
_HEADS = {}         # common git dir -> origin's heads from one live read, or Unknown
_HEADS_AT = {}      # the same key -> when that read was made (time.time)
_OBJECTS = set()    # commits verified here this pass (a failed lookup is never kept across a fetch)
_FETCH_ERRORS = {}  # an unavailable observed object is not fetched again for each entry in the same pass
_TIPS_ASKED = set()   # (common git dir, sha) of recorded tips asked of origin this pass, or (dir, "") once it hung (fetch_tips)
_RETRIED = set()    # repos whose unanswered snapshot a gate has asked again this pass (retry_unanswered)
_MODS = {}
SHA_FULL = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


class Unknown(Exception):
    """A step that could not tell: the verdict is `unknown`, which holds."""


def _ungate(env):
    """ENV without wharf's gh gate, as the core's import leaves this process's own: its folder off PATH and the GH_TOKEN
    that is no token (the core's GH_NO_TOKEN) gone. Git runs here before the core loads, and without the GIT_CONFIG_*
    pairs that name the gate's credential helper: the host's own would hand that value to git as the password."""
    if env.get("GH_TOKEN") == "gh-gate":
        del env["GH_TOKEN"]
    path = env.get("PATH", "")
    if "gate" in path:
        env["PATH"] = os.pathsep.join(d for d in path.split(os.pathsep) if os.path.basename(d.rstrip("/")) != "gate"
                                      or not os.path.isfile(os.path.join(d, "git-credential")))
    return env


def _git_env():
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C", LANG="C")
    for k in [k for k in env if k.startswith("GIT_") and k not in ("GIT_TERMINAL_PROMPT", "GIT_SSH", "GIT_SSH_COMMAND",
                                                                       "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM")]:
        env.pop(k, None)   # a hook's GIT_DIR or GIT_INDEX_FILE would aim every step at the caller's repo
    if not env.get("GIT_SSH_COMMAND"):
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes -o ConnectTimeout=15"
    return _ungate(env)


def _git(repo, *args, timeout=GIT_TIMEOUT, errors="replace", raw=False, input=None):
    env = _git_env()
    try:
        # errors="replace": a file or message holding a byte that is not UTF-8 reads with U+FFFD, never a
        # UnicodeDecodeError out of every reader (ship-queue's landing review: next-guard refused a plain chain's --next)
        return subprocess.run(["git", "-C", str(repo)] + list(args), capture_output=True, text=not raw,
                              errors=None if raw else errors,
                              timeout=timeout, env=env, **({} if input is None else {"input": input}))
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "timeout")
    except OSError as x:
        return subprocess.CompletedProcess(args, 125, "", str(x))


def _out(repo, *args):
    r = _git(repo, *args)
    return r.stdout.strip() if r.returncode == 0 else ""


def _must(repo, *args):
    """stdout of a git step that has to answer, else Unknown."""
    r = _git(repo, *args)
    if r.returncode != 0:
        raise Unknown("git %s failed (%s)" % (args[0], (r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1][:120]))
    return r.stdout


# A pass's shared readers (pass_open): a queue sweep asks git some 2,500 times whether a commit is here, what a ref
# names and which commit holds which, and on a busy Mac starting a process for each costs far more than its answer
# (issue sweep-serial-judge). One `cat-file` a repo answers the first two, still read from disk at each question, and
# one `rev-list` the third, which never changes for two full hashes. A reader that cannot say answers None, and the
# caller asks git as it does outside a pass. "From disk" is as git's own long-lived process reads it: it keeps an object
# it has opened, and sees a packed-refs rewrite by the file's stat.
_PASS = None   # {"readers": {}, "histories": {}} between pass_open and pass_close, else None
_PASS_LOCK = threading.RLock()   # the sweep's tickers run on threads


class _Reader:
    """One `cat-file --batch-check` of REPO, with ENV_ADD in its environment, asked many times."""

    def __init__(self, repo, env_add):
        self.proc, self.rest = None, b""
        try:
            self.proc = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch-check=%(objectname) %(objecttype)"],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         bufsize=0, env=dict(_git_env(), **env_add))
        except OSError:
            pass

    def ask(self, names):
        """The commit each of NAMES peels to now, "" for none, or None: it did not answer, and is not asked again."""
        if self.proc is None or any("\n" in n or "\0" in n for n in names):
            return None
        until, rows, whole = time.monotonic() + GIT_TIMEOUT, [], False
        try:
            for name in names:   # one at a time: a pipe full of questions would never read its answers
                self.proc.stdin.write(("%s^{commit}\n" % name).encode("utf-8", "surrogateescape"))
                while b"\n" not in self.rest:
                    left = until - time.monotonic()
                    if left <= 0 or not select.select([self.proc.stdout], [], [], left)[0]:
                        raise OSError("no answer in time")
                    got = os.read(self.proc.stdout.fileno(), 65536)
                    if not got:
                        raise OSError("it ended")
                    self.rest += got
                row, _, self.rest = self.rest.partition(b"\n")
                sha, _, kind = row.decode("utf-8", "replace").partition(" ")
                rows.append(sha if kind == "commit" and SHA_FULL.fullmatch(sha) else "")
            whole = True
        except (OSError, ValueError):
            return None
        finally:
            if not whole:   # an answer left unread would be taken as the next question's
                self.close()
        return rows

    def close(self):
        proc, self.proc = self.proc, None
        if proc is None:
            return
        for end in (proc.stdin, proc.stdout):
            try:
                end.close()
            except OSError:
                pass
        try:
            proc.wait(timeout=2)   # its questions ended, so it does
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


class _History:
    """REPO's commits and their parents, from one `rev-list` of every ref and one more for a tip no ref held then."""

    def __init__(self, repo):
        self.repo, self.parents, self.base, self.sets = repo, {}, None, OrderedDict()
        self.dead, self.lost = False, set()   # no read of the whole answered; tips no read listed: neither is read again

    def _load(self, *args):
        r = _git(self.repo, "rev-list", "--parents", *args)
        if r.returncode:
            return False
        for line in r.stdout.splitlines():
            sha, *held = line.split(" ")
            self.parents[sha] = held
        return True

    def _holds(self, sha):
        if sha in self.parents:
            return True
        if self.dead or sha in self.lost:
            return False
        if self.base is None:
            # SHA with every ref; a ref whose commit is lost fails that whole read, so then SHA alone
            if self._load(sha, "--all", "--") or self._load(sha, "--"):
                self.base = sha
            else:
                self.dead = _exists(self.repo, sha)   # a commit that is not here says nothing of the others
        else:
            self._load(sha, "^" + self.base, "--")   # what base holds is here already, so the walk below never ends early
        if sha not in self.parents:
            self.lost.add(sha)
        return sha in self.parents

    def held(self, sha):
        """Every commit SHA holds, itself included."""
        if sha in self.sets:
            self.sets.move_to_end(sha)
            return self.sets[sha]
        seen, stack = {sha}, [sha]
        while stack:
            for up in self.parents[stack.pop()]:
                if up not in seen:
                    seen.add(up)
                    stack.append(up)
        self.sets[sha] = seen
        if len(self.sets) > 32:
            self.sets.popitem(last=False)
        return seen

    def anc(self, a, b):
        return a in self.held(b) if self._holds(a) and self._holds(b) else None

    def base_of(self, a, b):
        """Their merge-base, or None where there is not exactly one best (git picks by its own order then)."""
        if not self._holds(a) or not self._holds(b):
            return None
        other, first, seen, stack = self.held(b), set(), {a}, [a]
        while stack:   # from A down to the first commits B holds too: every best one is among them
            sha = stack.pop()
            if sha in other:
                first.add(sha)
                continue
            for up in self.parents[sha]:
                if up not in seen:
                    seen.add(up)
                    stack.append(up)
        best = [x for x in first if not any(x != y and x in self.held(y) for y in first)] if len(first) <= 8 else []
        return best[0] if len(best) == 1 else None


def pass_open():
    """Share one reader a repo until pass_close, for a process that judges many branches in one go."""
    global _PASS
    pass_close()
    _PASS = {"readers": {}, "histories": {}}


def pass_close():
    global _PASS
    with _PASS_LOCK:
        _RECENT_PASS.clear()
        if PR_BATCHES:
            PR_BATCHES.clear()
            _PR_AT.clear()
            _LIVE_AT.clear()
            _PAGE_MISSED.clear()
            _ASKED.clear()   # no derived verdict from a batch survives the pass
        shared, _PASS = _PASS, None
        for reader in (shared or {}).get("readers", {}).values():
            reader.close()


def pass_commits(repo, names, env_add=None):
    """The commit each of NAMES peels to now, "" for none, read by the pass's one process for REPO and ENV_ADD; None
    outside a pass or where it did not answer."""
    with _PASS_LOCK:
        if _PASS is None:
            return None
        env_add = dict(env_add or {})
        key = (str(repo), tuple(sorted(env_add.items())))
        if key not in _PASS["readers"]:
            _PASS["readers"][key] = _Reader(repo, env_add)
        return _PASS["readers"][key].ask([str(n) for n in names])   # a queue entry's tip is data: any host may put a number


def _pass_history(repo, ask, a, b):
    """ASK ("anc" or "base_of") of the pass's history of REPO, or None: no pass, no two full hashes, a shallow clone,
    whose history can deepen, or a commit its reads did not list."""
    if _PASS is None or not (SHA_FULL.fullmatch(str(a or "")) and SHA_FULL.fullmatch(str(b or ""))):
        return None
    with _PASS_LOCK:
        if _PASS is None or os.path.lexists(os.path.join(git_dir(str(repo)), "shallow")):
            return None
        history = _PASS["histories"].setdefault(str(repo), _History(repo))
        try:
            return getattr(history, ask)(a, b)
        except KeyError:   # a parent no read listed: this history is not whole, so git says
            return None


def _exists(repo, sha):
    key = (repo, sha)
    if key not in _OBJECTS and sha:
        got = pass_commits(repo, [sha])
        if got[0] if got else _git(repo, "cat-file", "-e", "%s^{commit}" % sha).returncode == 0:
            _OBJECTS.add(key)
    return key in _OBJECTS


@lru_cache(maxsize=8192)
def _anc(repo, a, b):
    """True, False — or Unknown: `merge-base --is-ancestor` says 1 for no and anything else for a failure, which
    read as "no" handed a branch on main to a proof that then called it merged (the landing review)."""
    known = _pass_history(repo, "anc", a, b)
    if known is not None:
        return known
    r = _git(repo, "merge-base", "--is-ancestor", a, b)
    if r.returncode in (0, 1):
        return r.returncode == 0
    raise Unknown("merge-base --is-ancestor failed (exit %d)" % r.returncode)


@lru_cache(maxsize=8192)
def _pair_base(repo, a, b):
    return _pass_history(repo, "base_of", a, b) or _must(repo, "merge-base", a, b).strip()   # a failure raises, and lru_cache keeps no raise


def merge_base(repo, a, b):
    """`git merge-base A B`, or Unknown. Kept by the pair, which has one answer for good: judge asked it up to six times
    of one branch, a third of a queue sweep's git calls. Asked anew where that does not hold: a word that is no full sha
    can move, and a shallow clone's history can deepen."""
    if SHA_FULL.fullmatch(a) and SHA_FULL.fullmatch(b) and not os.path.lexists(os.path.join(git_dir(str(repo)), "shallow")):
        return _pair_base(repo, a, b)
    return _pair_base.__wrapped__(repo, a, b)


def _commits(repo, names):
    """The commit each of NAMES peels to now, "" for one that names none, in NAMES' order: `rev-parse --verify` of
    `<name>^{commit}`, read in one git process. A batch git did not answer in full is asked name by name."""
    got = pass_commits(repo, names)
    if got is not None:
        return got
    r = _git(repo, "cat-file", "--batch-check=%(objectname) %(objecttype)", input="".join("%s^{commit}\n" % n for n in names))
    rows = r.stdout.splitlines()
    if r.returncode or len(rows) != len(names):
        return [_out(repo, "rev-parse", "--verify", "-q", "%s^{commit}" % n) for n in names]
    return [sha if kind == "commit" else "" for sha, _, kind in (row.partition(" ") for row in rows)]


def _mod(name, path):
    if name not in _MODS:
        m = None
        try:
            if path:
                from importlib.machinery import SourceFileLoader  # noqa: PLC0415
                import importlib.util  # noqa: PLC0415
                ld = SourceFileLoader(name, str(path))
                m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
                ld.exec_module(m)
        except Exception:   # a core it cannot find, a file mid-edit: that road's proof is not asked
            m = None
        _MODS[name] = m
    return _MODS[name]


def core():
    if "common" not in _MODS:
        try:
            sys.path.insert(0, str(HERE.parent / "lib"))
            import core_path  # noqa: PLC0415
            core_path.add()
            import common  # noqa: PLC0415
            _MODS["common"] = common
        except Exception:
            _MODS["common"] = None
    return _MODS["common"]


def branches_mod():
    """wharf's branches.py through the core's tool lookup (as wharf's runner loads it), or None."""
    c = core()
    return _mod("branches", c.tool("branches.py") if c else None)


@lru_cache(maxsize=128)
def main_name(repo):
    """The repo's main: workflow.json's `main` in the repo's main checkout, else `main` (branches.main_branch)."""
    return main_read(repo) or "main"


def main_read(repo):
    """main_name's read, uncached: None where a workflow.json is there and none of them read, origin's default branch where
    none names a main."""
    top, torn = _out(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"), False
    for root in [Path(repo)] + ([Path(top).parent] if top else []):
        try:
            return json.loads((root / ".claude" / "workflow.json").read_text()).get("main") or _default_main(repo)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, AttributeError):
            torn = True
    return None if torn else _default_main(repo)


def _default_main(repo):
    """`main`, unless this clone's origin has none: then the branch origin/HEAD names, else `master`. A read git did not
    answer is `main`, as before."""
    def has(name):
        return _git(repo, "rev-parse", "--verify", "-q", "refs/remotes/origin/%s^{commit}" % name).returncode
    if has("main") != 1:
        return "main"
    head = _out(repo, "symbolic-ref", "-q", "refs/remotes/origin/HEAD")[len("refs/remotes/origin/"):]
    for name in (head, "master"):
        if name and not name.startswith("claude/") and has(name) == 0:
            return name
    return "main"


@lru_cache(maxsize=128)
def git_dir(repo):
    return os.path.realpath(_must(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())


@lru_cache(maxsize=128)
def remote_key(repo):
    return git_dir(str(repo)), _out(repo, "config", "--get", "remote.origin.url")


def remote_heads(repo):
    """One live origin snapshot per repo per pass, shared by every branch and linked worktree. Failures
    are kept only for this pass too; reset() starts the next one. Never substitute tracking refs."""
    key = remote_key(str(repo))
    if key not in _HEADS:
        try:
            if not key[1]:
                raise Unknown("no origin")
            raw = _must(repo, "ls-remote", "--heads", "origin")
            _HEADS[key] = {ref: sha for sha, ref in (line.split("\t", 1) for line in raw.splitlines() if "\t" in line)}
        except Unknown as x:
            _HEADS[key] = x if not key[1] else Unknown("%s: %s" % (ORIGIN_UNANSWERED, x))
        _HEADS_AT[key] = time.time()
    if isinstance(_HEADS[key], Unknown):
        raise _HEADS[key]
    return _HEADS[key]


def retry_unanswered(repo):
    """Drop REPO's unanswered snapshot once per pass, so the next read asks origin again: a gate that would run work
    on "origin did not answer" retries a blip as main's per-entry read did (the fix round's review, item 9), and a
    down origin costs one more ls-remote per pass, never one per entry. A failed fetch of an observed tip is the
    same blip (round 1's review, item 4): its pass-long mark is dropped too, so main's sha is fetched again."""
    try:
        key = remote_key(str(repo))
    except Unknown:
        return
    if key in _RETRIED:
        return
    fetch_failed = [k for k in _FETCH_ERRORS if k[0] == key[0]]
    if isinstance(_HEADS.get(key), Unknown) or fetch_failed:
        _RETRIED.add(key)
        if isinstance(_HEADS.get(key), Unknown):
            _HEADS.pop(key)
        for k in fetch_failed:
            _FETCH_ERRORS.pop(k)


def fetch_tips(repo, branch, shas, recheck=None):
    """Bring the recorded tips SHAS of BRANCH that are not here from origin, each by its full sha: a branch rewritten and
    deleted at its landing leaves an entry's `seen` in no ref, so a clone that never fetched it held the entry for good,
    though GitHub still serves the commit (2026-12-26: a merged predecessor read `unknown` on every builder clone). It
    only adds objects: no ref, no tag, no FETCH_HEAD, and the caller looks again at what is here, so a sha origin
    refuses, a hang and a word that is no full sha leave the tip missing, which holds as before.
    One fetch names them all; a refusal of one fails the whole, so then each alone, all within GIT_TIMEOUT. A sha that
    did not come is asked again only after RECHECK seconds (the proof file's `tips_asked`; None: at once) and never twice
    in a pass; an origin that hung is asked for no other branch's tips that pass."""
    top, end = git_dir(str(repo)), time.monotonic() + GIT_TIMEOUT
    row = proofs(repo).get(branch)
    kept = row.get("tips_asked") if isinstance(row, dict) else None
    kept = {x: at for x, at in kept.items() if isinstance(at, int)} if isinstance(kept, dict) else {}

    def due(sha):
        age = None if recheck is None else stamp_age(kept, sha)
        return bool(SHA_FULL.fullmatch(str(sha))) and (top, sha) not in _TIPS_ASKED and (age is None or age >= recheck)

    ask = [x for x in dict.fromkeys(shas) if due(x)]
    if not ask or (top, "") in _TIPS_ASKED:
        return

    def fetch(*want):
        left = end - time.monotonic()
        rc = _git(repo, "fetch", "-q", "--no-tags", "--refmap=", "--no-write-fetch-head", "origin", *want,
                  timeout=left).returncode if left > 0 else 124
        if rc == 124:
            _TIPS_ASKED.add((top, ""))
        return rc

    _TIPS_ASKED.update((top, x) for x in ask)
    if fetch(*ask) not in (0, 124) and len(ask) > 1:
        for x in ask:
            if fetch(x) == 124:
                break
    lost = [x for x in ask if not _exists(repo, x)]
    if lost:
        kept.update(dict.fromkeys(lost, int(time.time())))
        keep_proof(repo, branch, tips_asked=dict(sorted(kept.items(), key=lambda kv: -kv[1])[:TIPS_KEEP]))


def origin_tip(repo, branch):
    """The snapshot's tip, empty for an absent branch, None for an unanswered origin."""
    try:
        return remote_heads(repo).get("refs/heads/%s" % branch, "")
    except Unknown:
        return None


def live_tip(repo, branch):
    """Origin's tip of BRANCH read now, past this pass's snapshot: empty for an absent branch, None for an unanswered
    origin. One ls-remote of one ref, for the rare reader that must tell a snapshot gone stale from a tip origin
    never held (a positive gate, gone or closed answer); it never updates the snapshot."""
    ref = "refs/heads/%s" % branch
    r = _git(repo, "ls-remote", "origin", ref)
    if r.returncode:
        return None
    return next((sha for sha, _, name in (line.partition("\t") for line in r.stdout.splitlines()) if name == ref), "")


def heads(repo, branch, fetch=True):
    """(main's sha, branch's sha or None). Live heads share one snapshot; missing objects are fetched by
    those exact shas. No-fetch readers retain their tracking-ref road and never borrow a live snapshot."""
    main = main_name(repo)
    if not fetch:
        if not _out(repo, "config", "--get", "remote.origin.url"):
            raise Unknown("no origin")
        m = _out(repo, "rev-parse", "--verify", "-q", "refs/remotes/origin/%s^{commit}" % main)
        if not m:
            raise Unknown("origin/%s is not here" % main)
        return m, _out(repo, "rev-parse", "--verify", "-q", "refs/remotes/origin/%s^{commit}" % branch) or None
    got = remote_heads(repo)
    m, tip = got.get("refs/heads/%s" % main), got.get("refs/heads/%s" % branch)
    if not m:
        raise Unknown("origin has no %s" % main)
    for sha in (m, tip):
        if (git_dir(str(repo)), sha) in _FETCH_ERRORS:
            raise _FETCH_ERRORS[git_dir(str(repo)), sha]
    missing = [sha for sha in dict.fromkeys(x for x in (m, tip) if x) if not _exists(repo, sha)]
    if missing:
        f = _git(repo, "fetch", "-q", "--no-tags", "--refmap=", "origin", *missing)
        if f.returncode or any(not _exists(repo, sha) for sha in missing):
            if len(missing) > 1:   # one sha origin no longer serves must not mark main's as unfetchable for the pass
                for sha in missing:
                    if not _exists(repo, sha):
                        _git(repo, "fetch", "-q", "--no-tags", "--refmap=", "origin", sha)
            why = Unknown("%s: could not fetch the observed tips from it" % ORIGIN_UNANSWERED)
            for sha in [x for x in missing if not _exists(repo, x)]:
                _FETCH_ERRORS[git_dir(str(repo)), sha] = why
            if any(not _exists(repo, sha) for sha in missing):
                raise why
    return m, tip


def sighting(repo, branch, fetch=True):
    """The predecessor as dispatch records it at enqueue: {"branch", "seen": its tip on origin or "", "work":
    whether main (read in the same ls-remote) lacked it, "fork": its merge-base with that main when work}. Work
    is a sighting judge() trusts later; an answer that could not tell records none."""
    out = {"branch": branch, "seen": "", "work": False, "fork": ""}
    try:
        m, tip = heads(repo, branch, fetch)
        if tip:
            out["seen"] = tip
            if not _anc(repo, tip, m):
                out.update(work=True, fork=merge_base(repo, tip, m))
    except Unknown:
        pass
    return out


DROPPED = ("docs/handoff/",)   # /finish removes the brief (step 5): a path no landing ever brings to main
_ASKED = {}       # (repo, branch, known tips, fetch) -> (when, raw answer, gh_unknown): GitHub's, reused in this process
SAID_KEEP = 4     # the proof file's `<stamp>_said`: GitHub's last answers per known-tips set, the newest this many
TIPS_KEEP = 16    # the proof file's `tips_asked`: the recorded tips of a branch origin did not give, the newest this many
ASKED_KEEP = 300  # how long: one sweep judges a branch twice (its landing read, then park_spent), never twice asked
_RECENT = {}      # origin slug -> (when, recent_merges' answer, events by branch, _reach), this process
_RECENT_PASS = set()   # repositories whose recent page this grouped sweep or poll has already read
_CLOSES = {}      # origin slug -> {head branch: when its newest unmerged PR closed}, off the same page (recent_closes)
RECENT_PAGE = 100 # recent_merges' one page: about a day of this fleet's merges; an older merge waits its recheck
RECENT_SKEW = 120 # a merge this close before the last ask still triggers one: clocks and GitHub's indexing lag
ORIGIN_UNANSWERED = "origin did not answer"   # the why of an unread origin (its heads or an observed tip): never `gone`
GH_DEFERRED = "GitHub not asked again yet"   # the why of a cached skip: never `gone`, never a terminal step
GH_RECHECK = 3000              # a reader that asks GitHub through the proof file (helm) asks a branch once per this:
                               # 600 spent the machine account's 5,000 an hour once the sweep was held (gh-quota-2,
                               # 2026-12-09: helm's board, stalls and ask poll on every host, 84 asks in 12 minutes
                               # on one host); a merge seen late only holds a stall or a card longer


@lru_cache(maxsize=2048)
def changed(repo, fork, tip):
    """The paths TIP changed since FORK (renames as delete + add), bar the ones /finish drops (DROPPED), or Unknown."""
    # read as bytes and decode each name strictly: _git reads leniently, and a name that is not UTF-8 would come back
    # with U+FFFD, a pathspec that matches nothing on either side, so a branch whose such file never reached main
    # would read landed (the landing review, round 3); a valid name that holds U+FFFD itself still reads (round 6)
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C", LANG="C")
    for k in [k for k in env if k.startswith("GIT_") and k not in ("GIT_TERMINAL_PROMPT", "GIT_CONFIG_GLOBAL",
                                                                       "GIT_CONFIG_SYSTEM")]:
        env.pop(k, None)   # as _git: a hook's GIT_DIR would aim the diff at the caller's repo
    try:
        r = subprocess.run(["git", "-C", str(repo), "diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", fork, tip],
                           capture_output=True, timeout=GIT_TIMEOUT, env=env)
    except (OSError, subprocess.TimeoutExpired) as x:
        raise Unknown("git diff %s..%s: %s" % (fork[:10], tip[:10], x))
    if r.returncode:
        raise Unknown("git diff %s..%s failed" % (fork[:10], tip[:10]))
    paths = []
    for raw in r.stdout.split(b"\0"):
        if not raw:
            continue
        try:
            p = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise Unknown("a path changed since the fork is not UTF-8")
        if not p.startswith(DROPPED):
            paths.append(p)
    return paths


@lru_cache(maxsize=MAX_COMMITS + 128)
def tree_entries(repo, treeish):
    """One bounded-argv tree read, reused across branches. Include directories for file/directory replacements;
    surrogateescape keeps invalid names distinct from real replacement characters."""
    r = _git(repo, "ls-tree", "-r", "-t", "-z", treeish, raw=True)
    if r.returncode:
        raise Unknown("ls-tree %s failed" % treeish[:10])
    # Decode bytes ourselves: text mode translates CR/CRLF, even with surrogateescape, corrupting path keys.
    raw = r.stdout.decode("utf-8", "surrogateescape")
    out = {}
    for item in raw.split("\0"):
        if item:
            meta, _, path = item.partition("\t")
            mode, _, rest = meta.partition(" ")
            # Share the unchanged names and mode/blob strings across main's history; only the maps differ.
            out[sys.intern(path)] = sys.intern("%s %s" % (mode, rest.split(" ")[-1]))
    return out


def entries(repo, treeish, paths):
    """{path: 'mode sha'} for the exact changed paths, absent paths absent."""
    tree = tree_entries(repo, treeish)
    return {p: tree[p] for p in paths if p in tree}


@lru_cache(maxsize=2048)
def own_work(repo, sha, main):
    """SHA holds work main lacks: it is not on MAIN, and its diff from their merge-base (the main it already
    holds, a merged-in main included) changes a path /finish keeps. A branch that merged main and resolved every
    path to main's side, or checked main's copy of a file out, has none (the second landing review)."""
    if _anc(repo, sha, main):
        return False
    return bool(changed(repo, merge_base(repo, sha, main), sha))


def scan_store(repo):
    """Own memo file, peer memo files and a common lock directory. Use the existing slot-share user/owner
    checks; never create a shared root or change its permissions. Unavailable shares use the clone alone."""
    local = Path(git_dir(str(repo))) / "claude"
    local.mkdir(parents=True, exist_ok=True)
    rc = _mod("landed_rc", HERE / "dispatch-rc")
    share = rc.slot_share() if rc else None
    if share:
        import pwd  # noqa: PLC0415
        me = pwd.getpwuid(os.getuid()).pw_name
        try:
            root = Path(share)
            # A share is provisioned with one private-write directory per Unix user, all publicly readable.
            rc.read_peer(share, me)
            peers = []
            for user in sorted(root.iterdir()):
                try:
                    rc.read_peer(share, user.name)
                    peers.append((user / "landed-scans.json", pwd.getpwnam(user.name).pw_uid))
                except Exception:   # cq: broad-silent another user's file (deep JSON's RecursionError too) never stops a scan
                    continue
            return root / me / "landed-scans.json", peers, root
        except Exception:   # cq: broad-silent an unreadable share falls back to the clone's own memo
            pass
    return local / "content-scans.json", [(local / "content-scans.json", os.getuid())], local


def share_owner():
    """The owner login a builder user's `wharf-runs/builder-source` names (builder-host make writes it), else None:
    on an owner's own login, or where it does not read. Whose "no match" a reader may take without scanning."""
    rc = _mod("landed_rc", HERE / "dispatch-rc")
    c = core()
    try:
        marker = Path(c.CONFIG) / "wharf-runs/builder-source"
        if not os.path.lexists(marker):
            return None
        owner = rc.slot_data(str(marker), marker.parent.stat().st_uid).get("owner")
        return owner if isinstance(owner, str) and owner else None
    except Exception:   # cq: broad-except an unreadable marker trusts no peer, so this user scans for itself
        return None


def scan_read(path, uid):
    """Use the slot-share's bounded, regular, owned-file reader for private memos too."""
    rc = _mod("landed_rc", HERE / "dispatch-rc")
    try:
        data = rc.slot_data(str(path), uid) if rc else {}
        return data if isinstance(data, dict) else {}
    except Exception:   # cq: broad-except a memo another user wrote (deep JSON raises RecursionError) reads as none
        return {}


def on_main_once(repo, tip, fork, main):
    """Memoize the immutable content scan, including no match, by every tip it examined. The users sharing
    one Mac's cap share these scans too. This is never a cached origin verdict: judge still reads current
    origin and every local/archived/required tip, and applies all its containment and vacuous-proof checks."""
    if not SCAN_CACHE_WRITE:
        return scan_main(repo, tip, fork, main)
    import fcntl  # noqa: PLC0415
    import hashlib  # noqa: PLC0415
    import time  # noqa: PLC0415
    key = hashlib.sha256(json.dumps([1, MAX_COMMITS, DROPPED, tip, fork, main]).encode()).hexdigest()

    def locked(lock):
        """The memo lock, bounded by GIT_TIMEOUT: an open fd once held, else None (the caller goes on without the
        memo). It covers only the memo files' reads and write, never a scan or a peer's check, so one process's git
        work never makes another wait (the landing review: a held lock serialized every scan on a Mac)."""
        fd = os.open(str(lock), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
        until = time.monotonic() + GIT_TIMEOUT
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return fd
            except BlockingIOError:
                if time.monotonic() >= until:
                    os.close(fd)
                    return None
                time.sleep(.05)
            except OSError:
                # a share where flock fails (ENOLCK, ENOTSUP) is no lock, never a leaked fd: scan without the memo
                os.close(fd)
                return None

    try:
        own, readers, lock = scan_store(repo)
        owner = share_owner() if own.name == "landed-scans.json" else None
        # flock on the existing directory's stable inode works across users without a new world-writable file.
        fd = locked(lock)
        if fd is None:
            # a holder past the bound is no reason to weaken a proof: scan here, the memo left alone
            return scan_main(repo, tip, fork, main)
        try:
            found = [(path, scan_read(path, uid).get(key, False)) for path, uid in readers]
        finally:
            os.close(fd)
        for path, at in found:
            if at is None:
                # a "no match" cannot be checked short of the scan, so only this user's own and, on a builder
                # login, its owner's stand; a builder's planted one never stops the owner's proof (round 1's
                # review, item 7), while builders still reuse the owner's walk
                if path == own or (owner and path.parent.name == owner and path.parent.parent == own.parent.parent):
                    return None
                continue
            if not re.fullmatch(r"[0-9a-f]{40}", str(at)):
                continue
            # A peer supplies a candidate commit, never authority to end work. Check its content locally.
            paths = changed(repo, fork, tip)
            if paths and _exists(repo, at) and at in main_commits(repo, fork, main, paths) \
                    and entries(repo, at, paths) == entries(repo, tip, paths):
                return at
        at = scan_main(repo, tip, fork, main)
        fd = locked(lock)
        if fd is None:
            return at
        try:
            data = scan_read(own, os.getuid())
            data.pop(key, None)
            data = dict(list(data.items())[-255:])   # bounded below slot_data's 64 KiB limit, no unbounded old-tip history
            data[key] = at
            tmp = own.with_name(".%s.%d.tmp" % (own.name, os.getpid()))
            try:
                tmp.write_text(json.dumps(data))
                tmp.chmod(0o644)
                os.replace(tmp, own)
            except OSError:
                pass   # cq: silent-handler an unwritable memo keeps the answer already computed
            finally:
                tmp.unlink(missing_ok=True)
        finally:
            os.close(fd)
        return at
    except Unknown:
        raise
    except Exception:   # cq: broad-except an unavailable or unreadable memo never weakens a proof, nor stops the pass
        return scan_main(repo, tip, fork, main)


def main_commits(repo, fork, main, paths):
    """The exact bounded first-parent history searched by a fresh proof and checked for a cached candidate."""
    return _must(repo, "rev-list", "--first-parent", "--max-count=%d" % MAX_COMMITS,
                 "%s..%s" % (fork, main), "--", *paths).split()


def scan_main(repo, tip, fork, main):
    """Road 1: the first-parent commit of MAIN, after FORK, at which every path TIP changed reads as at TIP —
    or None. Only commits that touched those paths are read (between them the paths do not change), newest
    first, MAX_COMMITS of them; a branch that changed nothing /finish keeps proves nothing."""
    paths = changed(repo, fork, tip)
    if not paths:
        return None
    want, at, touched = entries(repo, tip, paths), None, set(paths)
    # One `git log` names what each commit changed, so the paths at a commit are those at the one after it with that
    # one's changes undone. An ls-tree a commit cost a branch 300 forks: every landing touches CHANGELOG.md and TODO.md,
    # and helm's board and tick, which judge each old branch a pass, never finished (2026-12-12)
    for c, changes in _touching(repo, fork, main, paths):
        if at is None:
            at = entries(repo, c, paths)
        if at == want and entries(repo, c, paths) == want:   # a proof rests on the commit's own tree, never on the walk
            return c
        for path, before in changes:
            if path not in touched:   # a changed path's name is a folder here or there: the walk cannot follow it
                at = None
                break
            at.pop(path, None)
            if before:
                at[path] = before
    return None


def _touching(repo, fork, main, paths):
    """[(commit, [(path, its "mode sha" before that commit, None when it was absent)])] of MAIN's first-parent commits
    after FORK that touched PATHS, newest first, MAX_COMMITS of them, or Unknown."""
    out = _must(repo, "log", "-z", "--first-parent", "-m", "--raw", "--no-renames", "--no-abbrev", "--no-ext-diff",
                "--format=%x02%H", "--max-count=%d" % MAX_COMMITS, "%s..%s" % (fork, main), "--", *paths)
    got = []
    for block in out.split("\x02")[1:]:
        sha, _, rest = block.partition("\0")
        fields, changes = rest.split("\0"), []
        for meta, path in zip(fields[0::2], fields[1::2]):
            m = re.match(r"\n?:(\d{6}) \d{6} ([0-9a-f]{40,64}) [0-9a-f]{40,64} [A-Z]$", meta)
            if not m:
                raise Unknown("git log --raw read as no change (%r)" % meta[:80])
            changes.append((path, None if m.group(1) == "000000" else "%s %s" % m.groups()))
        got.append((sha, changes))
    return got


def launched_record(repo, branch, tips, main):
    """Road 2: bin/pr merge's line for BRANCH (written for a branch the merged one carried) whose commit every
    known tip is an ancestor of, and which itself held work main lacked (own_work against its merge-base: pr
    merge writes it once branches.prove holds, and prove's "merged" and "no net change" are the vacuous proofs
    this reader refuses — the second landing review). The line, or None."""
    bm = branches_mod()
    if not bm:
        return None
    claude = Path(git_dir(str(repo))) / "claude"   # launched_lines' two files, without its git call per judgement
    for line in bm.read_lines(claude / bm.LAUNCHED_NAME) + bm.read_lines(claude / bm.LANDED_NAME):
        name, sha, via = bm.parse_launched(line)
        if name == branch and sha and _exists(repo, sha) and all(_anc(repo, t, sha) for t in tips) \
                and own_work(repo, sha, main):
            return "%s at %s" % (via or "bin/pr merge", sha[:7])
    return None


PR_BATCHES = {}   # (origin slug, branch) -> one deferred query shared by up to 50 branches, installed by the queue
_PR_AT = {}   # (checkout, branch) -> (slug, request start time, rows), or None after a live look
_LIVE_AT = {}   # (checkout, branch) -> when this grouped pass last asked GitHub for that branch alone
_PAGE_MISSED = {}   # origin slug -> when fresh_page last asked for a newer page and got none, this grouped pass


def forget_prs(repo, branch):
    """Discard grouped rows and derived verdicts; return whether this branch had used a grouped answer."""
    grouped = bool(_PR_AT.get((str(repo), branch)))
    if PR_BATCHES:
        _PR_AT[str(repo), branch] = None
        for key in list(_ASKED) if grouped else ():   # a live read's kept answer stands, as with no batches
            if key[:2] == (str(repo), branch):
                del _ASKED[key]
    return grouped


def _observed(repo, branch):
    batch = _PR_AT.get((str(repo), branch))
    return batch[1] if batch else time.time()


def _reach(prs):
    """How far back an answered page of closed PRs shows every close, epoch seconds: 0 for a page that is not full, else
    its oldest update (a PR that closed later was updated later, so it is on the page). A row with no time: never."""
    import datetime  # noqa: PLC0415
    if len(prs) < RECENT_PAGE:
        return 0
    try:
        return min(datetime.datetime.fromisoformat(p["updated_at"].replace("Z", "+00:00")).timestamp() for p in prs)
    except (ValueError, TypeError, AttributeError, KeyError):
        return float("inf")


def _vouches(page, at):
    """PAGE (a _RECENT entry) answered and shows every merge and close since AT, so a row read then still stands."""
    return page[3] is not None and page[3] <= at - RECENT_SKEW


def fresh_page(repo, bound, since):
    """A grouped pass's recent-events page for a reader that accepts one BOUND seconds old: the pinned one, or one read
    now in its place where it is older. True where it vouches for rows read from SINCE on. A read that does not answer
    leaves the pinned page as it was, and is not repeated within BOUND."""
    c = core()
    slug = c and c.repo_slug(_out(repo, "config", "--get", "remote.origin.url") or "")
    if not slug or 0 <= time.time() - _PAGE_MISSED.get(slug, float("-inf")) < bound:
        return False
    kept, closes = _RECENT.get(slug), _CLOSES.get(slug)
    if not kept or slug not in _RECENT_PASS or not 0 <= time.time() - kept[0] < bound:
        _RECENT.pop(slug, None)
        recent_merges(repo)
        if slug not in _RECENT or _RECENT[slug][3] is None:
            _PAGE_MISSED[slug] = time.time()
            if kept:
                _RECENT[slug], _CLOSES[slug] = kept, closes or {}
            return False
    return _vouches(_RECENT[slug], since)


def view_at(repo, branch):
    """When what a grouped pass says of BRANCH was read: its last live look or its grouped row, or the pinned page where
    that is newer and vouches for it. With no live look a page older than the row counts instead (a deferred verdict
    rests on the page alone). Now with no batches."""
    if not PR_BATCHES:
        return time.time()
    live, c = _LIVE_AT.get((str(repo), branch)), core()
    at = _observed(repo, branch) if live is None else live
    slug = c and c.repo_slug(_out(repo, "config", "--get", "remote.origin.url") or "")
    page = _RECENT.get(slug) if slug in _RECENT_PASS else None
    if page and (_vouches(page, at) if page[0] > at else live is None):
        return page[0]
    return at


def _outdated(branch, batch):
    """Contradictory events invalidate rows and verdicts, allowing for clocks and GitHub's indexing lag."""
    import datetime  # noqa: PLC0415
    slug, at, rows = batch
    for number, field, newest in _RECENT.get(slug, (0, {}, {}))[2].get(branch, []):
        if newest >= at - RECENT_SKEW and not any(
                number and p.get("number") == number and p.get("state") == "closed" and p.get(field)
                and datetime.datetime.fromisoformat(p[field].replace("Z", "+00:00")).timestamp() >= newest for p in rows):
            return True
    return False


def _same_repo(pr, slug):
    """REST follows repository renames. Compare the two repositories GitHub returned before using the old URL."""
    if (pr.get("head") or {}).get("repo", {}) is None:
        return False   # a deleted fork's repository cannot stand for the base repository
    head, base = ((pr.get(side) or {}).get("repo") or {} for side in ("head", "base"))
    if head.get("id") and base.get("id"):
        return head["id"] == base["id"]
    return str(head.get("full_name", slug)).lower() == str(base.get("full_name") or slug).lower()


def _prs(repo, branch, recheck=None):
    """GitHub's pull requests whose head is BRANCH (head.ref checked), or Unknown when GitHub did not answer.
    RECHECK bounds grouped observations by this reader's interval. LANDED_PRS names a JSON file
    {branch: [pr, ...]} standing in for GitHub (the tests); None: no GitHub here."""
    stub = os.environ.get("LANDED_PRS")
    if stub:
        try:
            return [p for p in (json.loads(Path(stub).read_text()).get(branch) or []) if isinstance(p, dict)]
        except (OSError, ValueError):
            raise Unknown("the LANDED_PRS stand-in does not read")
    c = core()
    if not c or os.environ.get("LANDED_NO_GH"):
        return None
    slug = c.repo_slug(_out(repo, "config", "--get", "remote.origin.url") or "")
    if not slug:
        return None
    batch = PR_BATCHES.get((slug.lower(), branch))
    key = (str(repo), branch)
    if batch and _PR_AT.get(key, True) is not None:
        answer = batch().get(branch)
        if answer is not None:
            at, rows = answer
            bound = GH_RECHECK if recheck is None else recheck
            if 0 <= time.time() - at < bound:
                recent_merges(repo)   # one shared page, including when no earlier reader populated it
                if not _outdated(branch, (slug, at, rows)):
                    _PR_AT[key] = (slug, at, rows)
                    return rows
            forget_prs(repo, branch)   # contradictory event, or this reader's recheck of the observation is due
    from urllib.parse import quote  # noqa: PLC0415
    if PR_BATCHES:
        _LIVE_AT[key] = time.time()   # a failed ask too, as its caller's stamp counts it
    try:
        st, prs = c.api("GET", "/repos/%s/pulls?state=all&per_page=20&head=%s:%s" % (slug, slug.split("/")[0], quote(branch, safe="")))
    except Exception as x:   # any: GitHub's word could not be had
        raise Unknown("GitHub's pulls list failed (%s)" % type(x).__name__)
    if st != 200 or not isinstance(prs, list):
        raise Unknown("GitHub's pulls list gave %s" % (st or "no answer"))
    return [p for p in prs if isinstance(p, dict) and (p.get("head") or {}).get("ref") == branch
            and _same_repo(p, slug)]


def recent_merges(repo):
    """{head branch: when its newest PR merged into main, epoch seconds} of the RECENT_PAGE pull requests GitHub closed
    most recently in REPO's origin: one REST call per grouped pass, otherwise per ASKED_KEEP in this process. The
    trigger that lets a cached reader ask a branch at once, merged since it last asked, while it asks every other
    branch only once per recheck (gh-quota-3, 2026-12-09: every claim asked GitHub of each queued entry's predecessor,
    56 branches a claim on every clone, and spent the machine account's 5,000 an hour). {} where there is no GitHub,
    under the LANDED_PRS stand-in, or when GitHub did not answer: the deferral then stands, as before the trigger."""
    if os.environ.get("LANDED_PRS"):
        return {}
    c = core()
    if not c or os.environ.get("LANDED_NO_GH"):
        return {}
    slug = c.repo_slug(_out(repo, "config", "--get", "remote.origin.url") or "")
    if not slug:
        return {}
    import datetime  # noqa: PLC0415
    import time  # noqa: PLC0415
    kept = _RECENT.get(slug)
    # a grouped pass reads its own page first, so none is older than its rows, and pins it once it answered
    first = bool(PR_BATCHES) and slug not in _RECENT_PASS
    if PR_BATCHES:
        _RECENT_PASS.add(slug)
    if kept and not first and (PR_BATCHES and kept[3] is not None or 0 <= time.time() - kept[0] < ASKED_KEEP):
        return kept[1]
    got, closes, events, main = {}, {}, {}, main_name(repo)
    try:
        st, prs = c.api("GET", "/repos/%s/pulls?state=closed&sort=updated&direction=desc&per_page=%d" % (slug, RECENT_PAGE))
    except Exception:   # noqa: BLE001  # cq: broad-except an unread page proves nothing
        st, prs = 0, None
    for p in prs if st == 200 and isinstance(prs, list) else []:
        ref = (p.get("head") or {}).get("ref") if isinstance(p, dict) else None
        try:
            if not isinstance(p, dict) or not _same_repo(p, slug):
                continue
            at = datetime.datetime.fromisoformat(str(p.get("merged_at") or p.get("closed_at") or "").replace("Z", "+00:00")).timestamp()
        except (ValueError, TypeError, AttributeError):
            continue
        if not ref:
            continue
        field = "merged_at" if p.get("merged_at") else "closed_at"
        events.setdefault(ref, []).append((p.get("number"), field, at))   # whatever its base: it ended an open row
        if p.get("merged_at") and ((p.get("base") or {}).get("ref") or main) != main:
            continue
        into = got if p.get("merged_at") else closes
        into[ref] = max(at, into.get(ref, 0))
    _CLOSES[slug] = closes
    _RECENT[slug] = (time.time(), got, events, _reach(prs) if st == 200 and isinstance(prs, list) else None)   # a failed read too
    return got


def recent_closes(repo):
    """{head branch: when its newest unmerged PR closed, epoch seconds}, of recent_merges' one page: no call of its own."""
    recent_merges(repo)
    c = core()
    return _CLOSES.get(c.repo_slug(_out(repo, "config", "--get", "remote.origin.url") or ""), {}) if c else {}


def _before(repo, sha, when):
    """SHA was committed before WHEN (GitHub's ISO time): a copy of the branch from before /finish rewrote it
    (a stale local tip, the brief still in it), never work done after the PR merged."""
    import datetime  # noqa: PLC0415
    try:
        t = datetime.datetime.fromisoformat(str(when).replace("Z", "+00:00")).timestamp()
        return int(_must(repo, "log", "-1", "--format=%ct", sha).strip() or 0) < t
    except (ValueError, TypeError):
        return False


def held_by(repo, t, head, merged_at=None):
    """Tip T did nothing past HEAD: an ancestor of it, or (given MERGED_AT) a copy from before /finish rewrote
    the branch — no descendant of HEAD, committed before the merge."""
    if _anc(repo, t, head):
        return True
    return bool(merged_at) and not _anc(repo, head, t) and _before(repo, t, merged_at)


def merged_upstream(repo, branch, tips, main, fetch=True, recheck=None):
    """Road 3: GitHub's word — a PR from BRANCH into MAIN, merged, none from it open, and every known tip an
    ancestor of (or equal to) its head, or no descendant of it and committed before it merged (a copy from before
    /finish rewrote the branch; a descendant committed before the merge holds work the PR never had): the branch has done nothing since that PR landed (a name reused, or work committed after the merge,
    is no landing; the trap of a PR matched by branch name alone). Its head is fetched
    (the PR's own ref) when it is not here; with no tip known (every ref gone) the merged PR stands alone.
    (proof text, head, merged_at) or None; without FETCH a head not here is Unknown, never fetched; Unknown when GitHub did not answer (never `gone` for it)."""
    # two arguments where no interval is set: a helm of its own version may stand in here with the older adapter
    prs = _prs(repo, branch) if recheck is None else _prs(repo, branch, recheck)
    if not prs or any(p.get("state") == "open" for p in prs):
        return None
    for pr in sorted(prs, key=lambda p: str(p.get("merged_at") or ""), reverse=True):
        head = (pr.get("head") or {}).get("sha") or ""
        if not pr.get("merged_at") or (pr.get("base") or {}).get("ref") != main or not head:
            continue
        if tips:
            if not _exists(repo, head) and fetch:
                _git(repo, "fetch", "-q", "origin", "refs/pull/%s/head" % pr.get("number"))
            if not _exists(repo, head):
                raise Unknown("PR #%s's head %s is not here" % (pr.get("number"), head[:7]))
            if not all(held_by(repo, t, head, pr.get("merged_at")) for t in tips):
                continue
        return "its PR #%s merged into %s at %s" % (pr.get("number"), main, head[:7]), head, pr.get("merged_at")
    return None


def closed_unmerged(repo, branch, required_tip="", seen="", recheck=None, unread=None, copies=False):
    """A closed, unmerged PR superseded this branch's known work, or None. An open PR, missing object,
    unanswered origin/API or a tip past the closed head keeps the job. SEEN: origin's tip as the caller read it; a
    caller on a pass's snapshot confirms a positive answer live (landed_or_closed). A name alone proves nothing.
    RECHECK (seconds): GitHub is asked at most once per it per branch on this host, through the proof file's
    `gh_closed_checked`, a failed ask included; None has no such stamp (gh-quota, 2026-12-09): it takes a grouped pass's
    row where one is held (under GH_RECHECK old, unless the recent page contradicts it), else asks. A `closed` is
    confirmed live, except with COPIES (pr_end), whose caller asks again before it acts.
    UNREAD: a list that takes what did not read, so a None beside it is no answer (pr_end). COPIES: this clone's own refs
    may be copies from before the branch was rewritten, as merged_upstream takes them (held_by); never for a job's end."""
    unread = [] if unread is None else unread
    try:
        _, live = heads(repo, branch)
        if recheck is not None:
            age = stamp_age(proofs(repo).get(branch), "gh_closed_checked")
            if age is not None and age < recheck and recent_closes(repo).get(branch, 0) < time.time() - age - RECENT_SKEW:
                return None
        if recheck == 0:
            forget_prs(repo, branch)
        try:
            prs = _prs(repo, branch, recheck)
        finally:
            if recheck is not None:
                keep_proof(repo, branch, gh_closed_checked=int(_observed(repo, branch)))
        if not prs or any(p.get("state") == "open" for p in prs):
            return None
        tips = list(dict.fromkeys(t for t in [live, required_tip, seen] + [
            _out(repo, "rev-parse", "--verify", "-q", "%s^{commit}" % ref) for ref in (
                "refs/heads/%s" % branch, "refs/archive/%s" % branch, "refs/archive/origin/%s" % branch)] if t))
        if not tips:
            return None   # nothing known of its work anywhere: an answer (no PR proves a name), not a failed read
        if any(not _exists(repo, t) for t in tips):
            unread.append("a tip of it is not in this clone")
            return None
        for pr in prs:   # a merged PR holding this work is judge's to prove landed, never superseded; an older
            head = (pr.get("head") or {}).get("sha") or ""   # merge of the name, before the work, decides nothing
            if not pr.get("merged_at") or (pr.get("base") or {}).get("ref") != main_name(repo) or not head:
                continue
            if not _exists(repo, head):
                _git(repo, "fetch", "-q", "origin", "refs/pull/%s/head" % pr.get("number"))
            if not _exists(repo, head) or all(held_by(repo, t, head, pr.get("merged_at")) for t in tips):
                return None   # its head not here: it may hold the work, so no superseded on it
        for pr in prs:
            head = (pr.get("head") or {}).get("sha") or ""
            if pr.get("state") != "closed" or pr.get("merged_at") or not pr.get("closed_at") \
                    or (pr.get("base") or {}).get("ref") != main_name(repo) or not head:
                continue
            if not _exists(repo, head):
                _git(repo, "fetch", "-q", "origin", "refs/pull/%s/head" % pr.get("number"))
            if not _exists(repo, head):
                unread.append("the head of its PR #%s did not fetch" % pr.get("number"))
            elif all(_anc(repo, t, head) or copies and t not in (live, required_tip, seen)
                     and held_by(repo, t, head, pr.get("closed_at")) for t in tips):
                if not copies and _PR_AT.get((str(repo), branch)) is not None:
                    forget_prs(repo, branch)   # a reopen need not move the head. Confirm before ending the job.
                    return closed_unmerged(repo, branch, required_tip, seen, unread=unread)
                return "its PR #%s closed unmerged at %s" % (pr.get("number"), head[:7])
    except Unknown as x:
        unread.append(str(x))
    return None


def _merge_holds(repo, tip, pr):
    """Merged PR (into any base) may hold TIP, origin's of its branch: its head does (held_by), or that cannot be told."""
    head = (pr.get("head") or {}).get("sha") or ""
    return bool(pr.get("merged_at")) and (not (tip and head and _exists(repo, tip) and _exists(repo, head))
                                          or held_by(repo, tip, head, pr.get("merged_at")))


def pr_end(repo, branch, recheck):
    """(word, why) of BRANCH's pull requests, for a reader that asks whether a branch judged `waiting` can still land:
    `open` (one is), `merged` (one was, and its head holds origin's tip, or that cannot be told: never dead), `closed` (closed_unmerged's proof: WHY says it),
    `none` (no PR of it says anything, or no GitHub here), `unknown` (origin or GitHub did not answer). GitHub is asked
    at most once per RECHECK seconds per branch and origin tip on this host (a failed ask for ASKED_KEEP), and at once for
    a PR closed since (recent_closes); between, the kept answer stands (the proof file's `pr_end`). RECHECK 0 asks. A
    `closed` is confirmed against origin's tip read now: one pushed since the pass read it is `unknown`, and not kept."""
    import time  # noqa: PLC0415
    tip = origin_tip(repo, branch)
    if tip is None:
        return "unknown", ORIGIN_UNANSWERED
    row = proofs(repo).get(branch)
    kept = row.get("pr_end") if isinstance(row, dict) else None
    if isinstance(kept, dict) and kept.get("tip") == tip and kept.get("word"):
        age = stamp_age(kept, "at")
        bound = min(recheck, ASKED_KEEP) if kept["word"] == "unknown" else recheck
        if age is not None and age < bound and recent_closes(repo).get(branch, 0) < time.time() - age - RECENT_SKEW:
            return kept["word"], str(kept.get("why") or "")
    why, unread = "", []
    try:
        if not recheck:
            forget_prs(repo, branch)
        prs = _prs(repo, branch, recheck)
        if prs is None:
            return "none", ""   # no GitHub here: nothing was asked, nothing is kept
        if any(p.get("state") == "open" for p in prs):
            word = "open"
        else:
            why = (closed_unmerged(repo, branch, seen=tip, unread=unread, copies=True) or "") if prs else ""
            word = "closed" if why else "merged" if any(_merge_holds(repo, tip, p) for p in prs) else "unknown" if unread else "none"
            if word == "closed" and live_tip(repo, branch) != tip:
                return "unknown", "origin's tip of it moved, or did not answer, since this pass read it"
            why = why or "; ".join(unread)
    except Unknown as x:
        word, why = "unknown", str(x)
    keep_proof(repo, branch, pr_end={"at": int(_observed(repo, branch)), "tip": tip, "word": word, "why": why})
    return word, why


def proofs_file(repo):
    try:
        top = git_dir(str(repo))
    except Unknown:
        top = ""
    return Path(top or (Path(repo) / ".git")) / "claude" / "after-landed.json"


def proofs(repo):
    try:
        d = json.loads(proofs_file(repo).read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def stamp_age(pf, key):
    """Seconds since PF's stamp KEY, or None when there is none, it does not read, or it lies in the future (a clock
    stepped back): None asks GitHub, so a bad stamp never holds a read off."""
    import time  # noqa: PLC0415
    try:
        at = int(float((pf if isinstance(pf, dict) else {}).get(key) or 0))
    except (TypeError, ValueError, OverflowError):   # OverflowError: a hand-damaged `Infinity`
        return None
    age = time.time() - at
    return age if at and age >= 0 else None


def keep_proof(repo, branch, **fields):
    """BRANCH's line in the repo's proof file (its common git dir: every reader on this Mac, every worktree),
    merged with FIELDS, under a lock, through a temp name of this process's."""
    import fcntl  # noqa: PLC0415
    import time  # noqa: PLC0415
    p = proofs_file(repo)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p.with_name(".after-landed.lock"), "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            d = proofs(repo)
            row = d.get(branch)
            d[branch] = dict(row if isinstance(row, dict) else {}, at=int(time.time()), **fields)
            tmp = p.with_name(".after-landed.%d.tmp" % os.getpid())
            tmp.write_text(json.dumps(d, sort_keys=True, indent=1))
            os.replace(tmp, p)
    except OSError:
        pass


_REFLOGS = {}   # (repo, branch) -> (its log file's identity, what git read): a pass asks one branch's three times


def _reflog(repo, branch):
    """BRANCH's reflog, `<commit> <what>` a line, newest first. Kept while its file is the same one, unwritten since;
    a repo that keeps no such file is asked each time."""
    try:
        st = os.stat(os.path.join(git_dir(str(repo)), "logs/refs/heads", branch))
        at = (st.st_ino, st.st_size, st.st_mtime_ns)
    except (OSError, ValueError, Unknown):
        at = None
    kept = _REFLOGS.get((str(repo), branch))
    if at and kept and kept[0] == at:
        return kept[1]
    r = _git(repo, "reflog", "show", "--format=%H %gs", "refs/heads/%s" % branch)
    if at and not r.returncode:
        _REFLOGS[str(repo), branch] = at, r.stdout.strip()   # AT was read first: a line written since reads as changed
    return r.stdout.strip() if not r.returncode else ""


def reflog_fork(repo, branch, tip, main):
    """The local branch's fork, from its reflog's creation entry (`branch: Created from …`), when that commit is
    on MAIN — dispatch's `git branch … origin/<branch>` records a creation at the branch's own work tip, and a
    fork there drops every earlier commit from the proof (the second landing review) — and TIP still holds a
    `commit` entry of that reflog (wharf's own_work rule); else None."""
    lines = [l.partition(" ") for l in _reflog(repo, branch).splitlines()]
    if not lines or not lines[-1][2].startswith("branch: Created from"):
        return None
    fork = lines[-1][0]
    if not _anc(repo, fork, main):
        return None
    if not any(what.startswith("commit") and _anc(repo, sha, tip) for sha, _, what in lines):
        return None
    return fork


# An `--after` word: BRANCH, of the run's own repo, or REPO:BRANCH, a predecessor in another repo (chrome-run-gaps,
# 2026-11-19: a scope repo's step waited on a regatta branch, judged in its own clone, which never held it, and read
# "waiting not on origin yet" after the regatta PR merged). REPO is the queue's repo word (dispatch-queue's
# repo_word): relative to the projects folder, which differs per host, or absolute. A branch holds no `:`, so the
# last one splits them; no `..` part, so the word names a checkout under its own spelling only.
AFTER_RE = re.compile(r"(?:(/?[A-Za-z0-9._-][A-Za-z0-9._/-]{0,199}):)?(claude/[A-Za-z0-9._/-]{1,200})")


def after_word(word):
    """(repo word or "", branch) of an `--after` word, or None when it is neither form."""
    m = AFTER_RE.fullmatch(str(word or ""))
    if not m or (m.group(1) and ".." in m.group(1).split("/")):
        return None
    return (m.group(1) or "").rstrip("/"), m.group(2)


def after_repo(word, repo):
    """The checkout an `--after` word's predecessor is judged in: REPO (the run's own) for a bare branch, else the
    word's repo, relative to the core's projects folder (the home folder's projects without a core)."""
    w = after_word(word)
    if not w or not w[0]:
        return str(repo)
    if w[0].startswith("/"):
        return str(after_here(w[0]))
    return str(_projects() / w[0])


def _projects():
    c = core()
    return Path(getattr(c, "PROJECTS", None) or Path.home() / "projects")


def after_here(path):
    """PATH, an absolute repo spelling, as this host spells it: one that exists here is itself; one under another
    host's projects folder (a brief written on another Mac, `/Users/<them>/projects/regatta`) is the same part under
    this host's projects folder, which a brief's other host never shares (the landing review). Else PATH unchanged."""
    p = Path(path)
    if p.exists():
        return p
    base = _projects()
    parts = p.parts
    for i in range(1, len(parts) - 1):   # left to right, the first that exists: a repo may hold a folder of that name
        if parts[i] == base.name:
            cand = base.joinpath(*parts[i + 1:])
            if cand.exists():
                return cand
    return p


def after_canon(word, repo):
    """WORD as the queue spells it for a run of REPO: the bare branch when it names REPO itself, else REPO:BRANCH with
    the repo relative to the core's projects folder (absolute outside it), as dispatch-queue's repo_word writes it — so
    a brief's absolute spelling and the entry's word compare equal on any host (the build review). A word that does
    not parse comes back as it is."""
    w = after_word(word)
    if not w or not w[0]:
        return word
    try:
        p = Path(after_repo(word, repo)).resolve()
        if p == Path(repo).resolve():
            return w[1]
        base = _projects().resolve()
    except (OSError, RuntimeError):   # a link loop: the word as typed, which enqueue judges
        return word
    try:
        rel = str(p.relative_to(base))
    except ValueError:
        rel = str(p)
    return "%s:%s" % (rel, w[1])


BRANCH_IN = re.compile(r"claude/[A-Za-z0-9._/-]{1,200}")
# common.fence_opener/fence_closes rules, without requiring the optional core at brief-read time.
BRIEF_FENCE = re.compile(r"^\s*(`{3,}(?=[^`]*$)|~{3,})")
BRIEF_CLOSE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
BRIEF_AFTER = re.compile(r"^[\s*-]*[Aa]fter\**:\**\s+(.*)$")


def own_lines(text):
    """TEXT with fenced lines and lines indented 4+ spaces (or a tab) blanked: a brief that quotes a Ship:, Steps: or
    heading line in a code block names no step of its own (round 5 of the landing review)."""
    out, fence, indent = [], None, 0
    for line in (text or "").splitlines():
        f = (BRIEF_CLOSE if fence else BRIEF_FENCE).match(line)
        if fence or f:
            spaces = len(line) - len(line.lstrip())
            if not fence:
                fence, indent = f.group(1), spaces
            elif f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence) and spaces <= indent + 3:
                fence = None
            out.append("")
            continue
        out.append("" if re.match(r"^(?: {4}|\t)", line) else line)
    return "\n".join(out)


def brief_afters(text, repo, dedup=True, brief=False):
    """The predecessors a brief's `After:` line text names, in order, each as the queue spells it (after_canon). A whole
    REPO:BRANCH token is a predecessor in another repo; any other token gives each claude/* name in it, bare, as before
    chrome-run-gaps (`#822:claude/x`, `~/…:claude/x`, a bare URL). Tokens split at spaces and at `,` `;` `+` `|`, so
    `claude/a,claude/b` is two names (the landing review: the grep kept only the last); a markdown link's URL counts only where its text names no claude/* branch, so a URL never adds a bare name beside its text's REPO:BRANCH, and quotes,
    backticks, stars, brackets and parens around a token are no part of it. DEDUP=False keeps repeated occurrences.
    BRIEF=True reads a complete brief, taking only its unfenced, unindented After: fields through own_lines."""
    if brief:
        text = "\n".join(m.group(1) for line in own_lines(text).splitlines() if (m := BRIEF_AFTER.match(line)))
    out = []
    for line in str(text or "").splitlines():
        # a link's text names the predecessor where it names any claude/* branch; else its URL does (the second review:
        # `[the needs-chrome branch](…/tree/claude/x)` named one, and dropping every URL dropped it)
        line = re.sub(r"\[([^\]]*)\]\(([^)]*)\)",
                      lambda m: m.group(1) if BRANCH_IN.search(m.group(1)) else "%s %s" % (m.group(1), m.group(2)), line)
        for tok in re.split(r"[\s,;+|]+", line):
            while True:   # until stable: "`R:claude/x`." keeps its backtick past one pass (the finish review)
                t = tok.strip("`*()[]\"'<>").rstrip(".:!?")
                if t == tok:
                    break
                tok = t
            if not tok:
                continue
            if after_word(tok) and ":" in tok:
                names = [after_canon(tok, repo)]
            else:
                names = [m.rstrip(".") for m in BRANCH_IN.findall(tok)]
            for n in names:
                if n and (not dedup or n not in out):
                    out.append(n)
    return out


def _sha_of(s):
    return (s.get("sha") if isinstance(s, dict) else s) or ""


def judge(repo, branch, sightings=(), seen="", fetch=True, github=None, required_tip="", recheck=None,
          stamp="gh_checked", probe=False, observed_heads=None):
    """(verdict, why, new_sighting) for BRANCH of REPO against origin/<main> (the module's header). SIGHTINGS:
    {"sha", "fork"} (or a bare sha) seen on the branch while main lacked it; SEEN: the tip recorded at enqueue
    whatever it was (it tells a branch deleted from origin from one never pushed). GITHUB: ask road 3 — always
    when FETCH (the default); "cached" asks it at most once per GH_RECHECK per branch, through the proof file
    (helm's state(), which never fetches; the claim's after test), and at once for a PR merged since (recent_merges). REQUIRED_TIP: a finish's queued tip, included among the candidates
    and known tips; a content proof must hold that tip, never just an older local copy. RECHECK: "cached"'s spacing,
    GH_RECHECK when None; the queue's sweep passes SWEEP_GH_RECHECK (gh-quota, 2026-12-09: every host's sweep asked
    GitHub of every queued branch each 10 minutes, about 116 calls a sweep, and spent the machine account's 5,000).
    STAMP: the proof file's key "cached" reads and writes; the sweep keeps its own, so helm's fetch-less asks never
    hold off its fetching one. A cached skip with the branch off origin answers `unknown` (GH_DEFERRED), never
    `gone`: a gone branch is exactly where GitHub's merged PR decides (the landing review). PROBE: for a
    reader that needs a proved miss and may leave no judgement behind (redrive's listing, with GITHUB True): no landed
    proof or content scan is written down, and `waiting` or `gone` is said only where GitHub answered, no pull request
    of the branch is open, origin is known to have held it, every tip it was seen at is here and one of them is off
    main; else `unknown`. OBSERVED_HEADS: an exact (main, branch) pair the caller just verified on origin,
    with both objects here; use it without fetching or consulting tracking refs."""
    if not (Path(repo) / ".git").exists() and not _out(repo, "rev-parse", "--git-dir"):
        return "unknown", "no clone of the repo here", None
    import time  # noqa: PLC0415
    github = fetch if github is None else github
    main = main_name(repo)
    ref = "origin/%s" % main
    gh_unknown = None
    try:
        if observed_heads is None:
            m, live = heads(repo, branch, fetch)
        else:
            m, live = observed_heads
            if not all(SHA_FULL.fullmatch(str(x)) and _exists(repo, x) for x in (m, live)):
                raise Unknown("the observed origin pair is not here")
        # read afresh at every judgement: a local or archived ref that moved during the pass is a new tip to prove
        local, local_archived, origin_archived = _commits(repo, [r + branch for r in ("refs/heads/", "refs/archive/", "refs/archive/origin/")])
        local, archived = local or None, [x for x in (local_archived, origin_archived) if x]
        tips = [t for t in (live, local) if t]
        # every tip known to this reader, for roads 0, 2 and 3: a sighting or SEEN recorded but not here leaves
        # them unable to say the branch did nothing since (the third review: with every ref gone, a PR matched
        # by name alone proved work it never held)
        recorded = [x for x in [_sha_of(s) for s in sightings] + [seen, required_tip] if x]
        missing = [x for x in recorded if not _exists(repo, x)]
        if missing and fetch and not probe:   # a landing's rewrite may leave it in no ref here; origin may still hold it
            fetch_tips(repo, branch, missing, None if github is True else GH_RECHECK if recheck is None else recheck)
            missing = [x for x in missing if not _exists(repo, x)]
        known = list(dict.fromkeys(tips + archived + [x for x in recorded if x not in missing]))
        # road 0: a landing this Mac proved before (the proof file), while the branch has done nothing since
        pf = proofs(repo).get(branch) or {}
        pf = pf if isinstance(pf, dict) else {}
        head = pf.get("head") or ""
        if pf.get("landed") and head and _exists(repo, head) and not missing \
                and all(held_by(repo, t, head, pf.get("merged_at")) for t in known):
            return "landed", pf["landed"], None
        cands = [(t, None) for t in [live, local] + archived if t]   # (sha, the fork recorded with it or None)
        if local:
            cands.append((local, reflog_fork(repo, branch, local, m)))
        cands += [(_sha_of(s), (s.get("fork") if isinstance(s, dict) else None) or None) for s in sightings if _sha_of(s)]
        if required_tip:
            cands.append((required_tip, None))
        new = None
        if live and not _anc(repo, live, m):
            new = {"sha": live, "fork": merge_base(repo, live, m)}
        tried, proof, cand_unknown = set(), None, None
        for sha, fork in cands:
            if not _exists(repo, sha):
                continue
            try:   # one candidate's failed git step (a pathspec too long, a timeout) never sinks the others
                on_main = _anc(repo, sha, m)
                if fork and not (_exists(repo, fork) and _anc(repo, fork, m) and _anc(repo, fork, sha)):
                    fork = None
                if not fork:
                    if on_main:
                        continue   # on main with no fork recorded before: never written to, or reset onto main
                    fork = merge_base(repo, sha, m)
                if (sha, fork) in tried:
                    continue   # deduped on the resolved fork: (live, None) and its stored sighting are one scan
                tried.add((sha, fork))
                if not on_main and not own_work(repo, sha, m):
                    continue   # nothing of its own against the main it holds (main merged in and taken whole)
                at = (scan_main if probe else on_main_once)(repo, sha, fork, m)
                # a tip that descends from this candidate with work beyond it: the branch went on after the work
                # that landed, and a successor started now would lack it (the third review)
                if at and any(t != sha and _anc(repo, sha, t) and changed(repo, sha, t) for t in tips):
                    at = None
                if at and required_tip and (required_tip in missing or not held_by(repo, required_tip, sha)):
                    at = None
            except Unknown as x:
                cand_unknown = cand_unknown or str(x)
                continue
            if at:
                proof = ("every file it changed read so on %s at %s (its tip %s)" % (ref, at[:7], sha[:7]), sha, None)
                break
        def unseen(road):   # a road that would prove it, while a tip it was seen at is not here to hold against it
            return "%s would prove it, but a tip it was seen at (%s) is not here" % (road, missing[0][:7])
        if not proof:
            try:
                rec = launched_record(repo, branch, known, m)
            except Unknown as x:
                rec, cand_unknown = None, cand_unknown or str(x)
            if rec and missing:
                rec, cand_unknown = None, cand_unknown or unseen("bin/pr merge's record")
            if rec:
                proof = ("bin/pr merge recorded it: %s" % rec, tips[0] if tips else (archived[0] if archived else ""), None)
        gh_deferred = False
        if not proof and github:
            if github is True or probe or recheck == 0:
                forget_prs(repo, branch)
            tkey = ",".join(sorted(known))
            akey = (str(repo), branch, tkey, bool(fetch))
            kept = _ASKED.get(akey)
            keep_for = min(ASKED_KEEP, GH_RECHECK if recheck is None else recheck)
            kept = kept if kept and 0 <= time.time() - kept[0] < keep_for else None
            batch = _PR_AT.get(akey[:2])
            # a branch off origin that was seen: grouped rows may predate its merge, so neither a disappearance nor the
            # memo of "no merged PR" rests on them
            leaving = not live and bool(archived or local or seen or any(_sha_of(s) for s in sightings))
            if kept and batch and (leaving or _outdated(branch, batch)):
                forget_prs(repo, branch)
                kept = None
            said = pf.get(stamp + "_said")
            said = said if isinstance(said, dict) else {}
            mine = said.get(tkey) if isinstance(said.get(tkey), dict) else {}
            # A skip while the branch is on origin holds only `waiting`, which no answer changes but a merge. Off
            # origin it would decide `gone`, so it stands only on what GitHub said with the branch already off origin,
            # for these same tips; else the branch's leaving origin is asked about once (round 3 of the review: a
            # skip read as `unknown` for good starved a reader whose times fell inside another's window).
            age = None if github is True or kept or not (live or mine.get("off")) else stamp_age(pf, stamp)
            gh_deferred = not kept and age is not None and age < (GH_RECHECK if recheck is None else recheck)
            if gh_deferred:
                # a PR from it merged since this clone last asked (one page for every branch, recent_merges): asked
                # now, so a long recheck never makes a successor or a card wait on a merge (gh-quota-3)
                merged_at = recent_merges(repo).get(branch)
                if merged_at and merged_at >= time.time() - age - RECENT_SKEW:
                    gh_deferred = False
            raw = None
            if kept:
                raw, gh_unknown = kept[1], kept[2]   # asked already in this process: its answer, never a deferral
            elif gh_deferred and mine.get("none"):
                gh_deferred = False   # GitHub said no merged PR for these tips, off origin: its verdicts stand
            elif not gh_deferred:
                try:
                    raw = merged_upstream(repo, branch, known, main, fetch, recheck)
                    if raw is None and leaving and _PR_AT.get(akey[:2]):
                        forget_prs(repo, branch)
                        raw = merged_upstream(repo, branch, known, main, fetch, recheck)
                except Unknown as x:
                    gh_unknown = str(x)
                finally:
                    at = _observed(repo, branch)
                    _ASKED[akey] = (at, raw, gh_unknown)
                    # a failed ask too: a GitHub that is down is not asked on every render. Off origin a grouped row may
                    # predate the merge that deleted the branch, so it leaves no word for a later pass
                    if github == "cached" and (live or not _PR_AT.get(akey[:2])):
                        now = int(at)
                        said[tkey] = {"at": now, "off": not live, "none": raw is None and not gh_unknown}
                        said = dict(sorted(said.items(), key=lambda kv: -int((kv[1] or {}).get("at") or 0)
                                           if isinstance(kv[1], dict) else 0)[:SAID_KEEP])
                        keep_proof(repo, branch, **{stamp: now, stamp + "_said": said})
            proof = raw
            if proof and missing:   # after the cache too: a tip seen but not here refuses a reused answer alike
                proof, gh_unknown = None, unseen("its merged PR")
        if proof:
            if not probe:
                keep_proof(repo, branch, landed=proof[0], head=proof[1] or (tips[0] if tips else ""), merged_at=proof[2])
            return "landed", proof[0], None
        if gh_deferred and not live:   # ahead of a candidate's failed git step, which would read as gone's unknown
            return "unknown", "%s: its ref is off origin, and GitHub's word is still owed" % GH_DEFERRED, None
        if cand_unknown:
            return "unknown", cand_unknown, None
        if live and _anc(repo, live, m):
            return "unknown", ("its tip is on %s, but nothing shows a commit of its own — a branch never written to, "
                               "or one reset onto main, reads the same" % ref), None
        if probe and missing:
            return "unknown", "a tip it was seen at (%s) is not here to compare" % missing[0][:7], None
        if probe and known and all(_anc(repo, x, m) for x in known):   # live's rule above, for a branch off origin
            return "unknown", "every tip it was seen at is on %s, and nothing shows a commit of its own" % ref, None
        if probe and gh_unknown:
            return "unknown", "not on %s, and %s" % (ref, gh_unknown), None
        if probe and not (live or origin_archived or recorded):
            return "unknown", "it was never seen on origin", None
        if probe:
            prs = _prs(repo, branch)
            if prs is None:
                return "unknown", "not on %s, and GitHub was not asked" % ref, None
            if any(p.get("state") == "open" for p in prs):
                return "unknown", "its pull request is open", None
            # merged since road 3 read it (or since _ASKED kept that answer): judged once more, by a read after this one
            late = merged_upstream(repo, branch, known, main, fetch) if any(p.get("merged_at") for p in prs) else None
            if late:
                return "landed", late[0], None
        if live:
            return "waiting", "not on %s yet" % ref, new
        if gh_unknown:
            return "unknown", "its ref is off origin, and %s" % gh_unknown, None
        if archived:
            return "gone", "archived (refs/archive/…) and not proved on %s" % ref, None
        if local or seen or any(_sha_of(s) for s in sightings):
            return "gone", "deleted from origin and not proved on %s" % ref, None
        if not fetch:
            return "unknown", "not on origin as this Mac last fetched it, and nothing here proves it landed", None
        return "waiting", "not on origin yet", None
    except Unknown as x:
        return "unknown", str(x), None


def saw_live(repo, branch):
    """Whether this pass's snapshot of origin (remote_heads(), cached) holds BRANCH."""
    try:
        got = _HEADS.get(remote_key(str(repo)))
    except Unknown:
        return False
    return isinstance(got, dict) and bool(got.get("refs/heads/%s" % branch))


def seen_head(repo, branch):
    """(BRANCH's tip in this pass's snapshot of REPO's origin, "" for no such branch; when it was taken), or
    None with no snapshot: asks nothing."""
    try:
        key = remote_key(str(repo))
    except Unknown:
        return None
    got = _HEADS.get(key)
    return (got.get("refs/heads/%s" % branch, ""), _HEADS_AT.get(key, 0)) if isinstance(got, dict) else None


def forget_heads(repo, branch):
    """Drop this pass's snapshot of REPO's origin, so the next read asks again: a newer probe found origin changed
    under BRANCH. The snapshot is the repo's (bug-1701), so every branch's next read shares the one new ls-remote."""
    try:
        forget_prs(repo, branch)
        _HEADS.pop(remote_key(str(repo)), None)
    except Unknown:
        pass


CHECK_CI_MARK = "<!-- wharf-runs check --ci -->"   # check_ci.py's MARK and CURATED, which its PR bodies carry
CURATED_MARK = "curated by `/finish`"


def _past(wt, branch, shas):
    """Whether BRANCH holds work past every commit of SHAS a launch recorded: the record then says nothing of it (as
    wharf's branches.py trusts a launched line only while every tip is an ancestor of its commit). No sha, a record
    that names none, is never past; a commit this clone no longer holds is an old landing's, and the PR decides.
    A merge-base that fails otherwise (a timeout, a 128 on a commit the clone holds) is Unknown, as `_anc` reads it:
    read as past, it dropped a record standing on the tip and answered clear (round 2 of the fix round's review)."""
    shas = [s for s in shas if isinstance(s, str) and re.match(r"^[0-9a-f]{7,64}$", s)]
    for s in shas:
        r = _git(wt, "merge-base", "--is-ancestor", "refs/heads/%s" % branch, s)
        if r.returncode == 0:
            return False
        if r.returncode == 1 or (r.returncode == 128 and not _exists(wt, s)):
            continue
        raise Unknown("merge-base --is-ancestor failed (exit %d)" % r.returncode)
    return bool(shas)


def curated(wt, branch):
    """R11: `_curated`, a git read that raised (`_past`'s merge-base) read as 'unknown'."""
    try:
        return _curated(wt, branch)
    except Unknown as x:
        return "unknown", str(x)


def _curated(wt, branch):
    """R11 (docs/ships-default-2026-12-05.md): ('curated'|'clear'|'unknown', why) for dispatch's start merge.
    Skips a branch with a -raw backup, a launched record (autofinish.json or common dir's launched/landed) its tip has
    not moved past, or an open ready PR curated by `/finish` (check_ci's rule: a build CI PR is no curation). A git
    read that fails, an unreadable record or a GitHub API failure reads 'unknown' so the caller fails safe and never
    merges into a curated branch."""
    raw = _git(wt, "show-ref", "--verify", "--quiet", "refs/heads/%s-raw" % branch).returncode
    if raw == 0:
        return "curated", "has %s-raw backup" % branch
    gd = _out(wt, "rev-parse", "--path-format=absolute", "--git-dir")
    if raw != 1 or not gd:
        return "unknown", "git does not read here (exit %s)" % raw
    # show-ref's 1 is a missing ref and a malformed one alike (traps-landing): a loose file standing there, or a
    # for-each-ref that calls the ref broken, is a backup that does not read, never no backup
    cd = _out(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")
    fe = _git(wt, "for-each-ref", "--format=%(refname)", "refs/heads/%s-raw" % branch)
    if not cd or os.path.lexists(os.path.join(cd, "refs", "heads", "%s-raw" % branch)) or fe.returncode \
            or "broken ref" in (fe.stderr or ""):
        return "unknown", "the %s-raw ref does not read" % branch
    if gd:
        af = Path(gd) / "claude" / "autofinish.json"
        if af.exists():
            try:
                rec = json.loads(af.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                return "unknown", "autofinish.json does not read"
            if (isinstance(rec, dict) and rec.get("outcome") in ("launched", "landed")
                    and (not rec.get("branch") or rec.get("branch") == branch)
                    and not _past(wt, branch, [rec.get(k) for k in ("tip", "pushed", "end_tip")])):
                return "curated", "has launched autofinish record"
    cdir = _out(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not cdir:
        return "unknown", "git's common dir does not read here"
    if cdir:
        for name in ("launched", "landed"):
            f = Path(cdir) / "claude" / name
            if f.exists():
                try:
                    lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
                except OSError:
                    return "unknown", "%s does not read" % name
                for ln in lines:
                    parts = ln.split()
                    if parts and parts[0] == branch and not _past(wt, branch, parts[1:2]):
                        return "curated", "has %s record" % name
    try:
        forget_prs(wt, branch)   # needs the live body, draft flag and labels too
        prs = _prs(wt, branch)
    except Unknown as x:
        return "unknown", str(x)
    # check_ci's own rule (check_ci.py's needs_merge): a ready PR is curated when `/finish` said so in its body, or
    # when neither build CI's mark nor a hold note is there. A build's own `check --ci` readies its PR labelled
    # hold, with the mark: that PR is a build's, not a curation's, and its next fire still merges (round 1's S1)
    c = core()
    notes = tuple(getattr(c, "HOLD_NOTES", ()) or ()) if c else ()
    for pr in prs or []:
        if pr.get("state") != "open":
            continue
        if pr.get("draft") or pr.get("isDraft"):
            continue
        body = pr.get("body") or ""
        if CURATED_MARK not in body and (CHECK_CI_MARK in body or any(n and n in body for n in notes)):
            continue
        labels = [l.get("name") if isinstance(l, dict) else l for l in (pr.get("labels") or [])]
        kind = "held" if "hold" in labels else "ready"
        num = pr.get("number")
        return "curated", "has %s PR%s" % (kind, " #%s" % num if num else "")
    return "clear", "no curated backup, launched record or ready/held PR"


def reset():
    """The per-process caches, cleared (a long-lived reader re-judging later; the tests)."""
    _HEADS.clear()
    _OBJECTS.clear()
    _FETCH_ERRORS.clear()
    _TIPS_ASKED.clear()
    _RETRIED.clear()
    _ASKED.clear()
    _RECENT.clear()
    _CLOSES.clear()
    _REFLOGS.clear()
    pass_close()
    for fn in (git_dir, remote_key, main_name, _anc, _pair_base, changed, own_work, tree_entries):
        fn.cache_clear()


if __name__ == "__main__":
    # landed.py judge REPO BRANCH [--seen SHA] [--sighting SHA[:FORK]]... [--required-tip SHA] [--no-fetch]:
    # one line, `<verdict> <why>`;
    # BRANCH may be an --after word, OTHER:BRANCH, judged in OTHER's clone (after_repo);
    # landed.py sighting REPO BRANCH: the JSON enqueue records; landed.py main REPO: the main's name;
    # landed.py curated WT BRANCH: exit 0 curated/ready/held, 3 clear, 4 unknown;
    # exit 0 landed, 3 waiting or gone, 4 unknown (never 1: a crash exits 1, AGENTS.md's probe trap)
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "canon":   # landed.py canon REPO WORD...: each --after word as the queue spells it
        for w in a[2:]:
            print(after_canon(w, a[1]))
        sys.exit(0)
    if a[:1] == ["brief-afters"] and (len(a) == 2 or len(a) == 3 and a[2] == "--brief"):
        # landed.py brief-afters REPO [--brief]: values alone, or the complete brief; one name a line
        # bytes, never the locale's decoding: a non-UTF-8 byte in a brief crashed a UTF-8 shell's read (the finish review)
        for n in brief_afters(sys.stdin.buffer.read().decode("utf-8", "surrogateescape"), a[1], brief=len(a) == 3):
            print(n)
        sys.exit(0)
    if len(a) == 2 and a[0] == "main":
        print(main_name(a[1]))
        sys.exit(0)
    if len(a) == 3 and a[0] == "curated":
        v, why = curated(a[1], a[2])
        print("%s %s" % (v, why))
        sys.exit({"curated": 0, "clear": 3}.get(v, 4))
    if len(a) < 3 or a[0] not in ("judge", "sighting"):
        print("usage: landed.py judge|sighting REPO BRANCH [--seen SHA] [--sighting SHA[:FORK]]... [--required-tip SHA] [--no-fetch]", file=sys.stderr)
        sys.exit(2)
    verb, repo, br, rest = a[0], a[1], a[2], a[3:]
    if verb == "judge" and after_word(br):
        # an --after word as dispatch carries it: REPO:BRANCH is judged in that repo's clone here (after_repo)
        repo, br = after_repo(br, repo), after_word(br)[1]
    fetch, seen, sights, required_tip = "--no-fetch" not in rest, "", [], ""
    for i, x in enumerate(rest):
        if x == "--seen" and i + 1 < len(rest):
            seen = rest[i + 1]
        if x == "--required-tip" and i + 1 < len(rest):
            required_tip = rest[i + 1]
        if x == "--sighting" and i + 1 < len(rest):
            sha, _, fork = rest[i + 1].partition(":")
            sights.append({"sha": sha, "fork": fork})
    if verb == "sighting":
        print(json.dumps(sighting(repo, br, fetch)))
        sys.exit(0)
    v, why, _ = judge(repo, br, sights, seen, fetch, required_tip=required_tip)
    print("%s %s" % (v, why))
    sys.exit({"landed": 0, "waiting": 3, "gone": 3}.get(v, 4))
