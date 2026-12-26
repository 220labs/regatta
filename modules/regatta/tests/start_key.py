"""The start's key (docs/vendor-github-parity-redo-2026-12-21.md S14: R10): whose repository a session's start folder is in.

Each layout of the design's probes k1 and k4 (s10-redo-probes.md beside that doc), made with a real git, gives the key
they printed, as a stamper records it: the registry's key of `run_context.start_key(folder)`, a real path outside the
projects folder. The usual shapes, the held gate's findings by their number (F1 to F10), the two moves a run makes after
its stamp, a GIT_DIR in the caller's environment, a git that does not answer, and none at all. None is no key, which
fences every confidential scope. Then `start_own()` (S12): the folder's origin and branch, or None. Prints `ok`, else
each failure.

    python3 -I start_key.py <the core's hooks dir>
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HOOKS = os.path.abspath(sys.argv[1])
T = os.path.realpath(tempfile.mkdtemp(prefix="start-key-"))
os.environ.update({"HOME": os.path.join(T, "h"), "REGATTA_CONFIG": os.path.join(T, "cfg")})
os.makedirs(os.path.join(T, "h"))
os.makedirs(os.path.join(T, "cfg", "regatta"))
sys.path.insert(0, os.path.join(os.path.dirname(HOOKS), "tests"))
import own_config  # noqa: E402

own_config.own(T, "check.sh")
for k in list(os.environ):
    if k.startswith(("GIT_", "REGATTA_UNATTENDED", "CLAUDE", "DISPATCH_")):
        del os.environ[k]
sys.path.insert(0, HOOKS)
import common  # noqa: E402
import run_context as rc  # noqa: E402

P = os.path.join(T, "projects")
common.PROJECTS = Path(P)
FAILS = []
ENV = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1"}


def check(got, want, what):
    if got != want:
        FAILS.append("%s: got %r, want %r" % (what, got, want))


def git(*args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "gc.auto=0", "-c", "maintenance.auto=false",
                    *args], env=ENV, check=True, capture_output=True, stdin=subprocess.DEVNULL)


def repo(rel, under=P):
    d = os.path.join(under, rel)
    os.makedirs(d, exist_ok=True)
    git("init", "-q", "-b", "main", d)
    git("-C", d, "commit", "-q", "--allow-empty", "-m", "x")
    return d


def folder(rel):
    d = os.path.join(P, rel)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    return d


def write(path, text, how="w"):
    with open(path, how) as f:
        f.write(text)


def key(start):
    """What a stamper records for START."""
    k = common.repo_key(rc.start_key(start))
    return os.path.realpath(k) if k and os.path.isabs(k) else k


# ---- the usual shapes ----------------------------------------------------------------------------------------------
r = repo("r")
os.makedirs(os.path.join(r, "sub"))
check(key(os.path.join(r, "sub")), "r", "a checkout's subfolder")
tree = os.path.join(r, ".claude", "worktrees", "t")
git("-C", r, "worktree", "add", "-q", tree, "-b", "t")
check((rc.start_key(tree), key(tree)), (tree, "r"), "a linked worktree: its own top, its checkout's key")
check(key(folder("plain/x")), "plain/x", "a folder in no checkout")
os.symlink(P, os.path.join(T, "linked"))
check(rc.start_key(os.path.join(T, "linked", "r", "sub")), os.path.join(T, "linked", "r"), "the folder's own spelling is kept")
odd = repo("cr\r")
check(key(odd), "cr\r", "a name ending in a carriage return is kept")
check(key(os.path.join(P, "gone")), None, "a folder that is not there")
check([rc.start_key(x) for x in (None, "", "r", 7, "/x\0y")], [None] * 5, "no absolute folder")

# ---- the held gate's findings --------------------------------------------------------------------------------------
mono = repo("mono")
priv = folder("mono/private")
check(key(priv), "mono", "F1 before: a plain folder of a checkout")
cfg = os.path.join(mono, ".git", "config")
with open(cfg) as f:
    whole = f.read()
write(cfg, "[core]\n\tbare = true\n", "a")
check(key(priv), None, "F1: the checkout around it marked bare")
write(cfg, "[torn")
check(key(priv), None, "F1b: its config torn")
write(cfg, whole)

umb = repo("umbrella")
nested = repo("umbrella/open")
check(key(nested), "umbrella/open", "F2 before: a checkout nested in another")
os.remove(os.path.join(nested, ".git", "HEAD"))
check(key(nested), None, "F3: its HEAD removed, git names the one around it")
shutil.rmtree(nested)
check(key(nested), None, "F2: the nested checkout gone")

priv = folder("mono/private")
repo("mono/private")
check(key(priv), "mono/private", "F6 before: a whole checkout of its own")
for part in ("objects", "refs"):
    os.chmod(os.path.join(priv, ".git", part), 0o600)
    check(key(priv), None if os.getuid() else "mono/private", "F6: .git/%s git cannot search (root can)" % part)
    os.chmod(os.path.join(priv, ".git", part), 0o755)
head = os.path.join(priv, ".git", "HEAD")
with open(head) as f:
    was = f.read()
write(head, "ref:\x0crefs/heads/main\n")
check(key(priv), None, "F6: a form feed in HEAD")
write(head, was)
write(os.path.join(priv, ".git", "commondir"), "nowhere\n")
check(key(priv), None, "F7a: a commondir that leads nowhere")
other = repo("other")
git("-C", other, "worktree", "add", "-q", os.path.join(T, "x"), "-b", "x")
os.symlink(os.path.join(other, ".git", "worktrees", "x"), os.path.join(folder("mono/private"), ".git"))
check(key(priv), "mono/private", "F7b: a .git linked into another checkout's worktrees keys as main keys it")

bare = os.path.join(umb, "b.git")
for part in ("objects", "refs"):
    os.makedirs(os.path.join(bare, part))
for digit in "Aa":
    write(os.path.join(bare, "HEAD"), digit * 40 + "\n")
    check(key(bare), None, "F9: a bare repository in a checkout, HEAD of %s" % digit)
git("init", "-q", "--bare", os.path.join(P, "lone.git"))
check(key(os.path.join(P, "lone.git")), "lone.git", "F9: a bare repository in no checkout is itself")

notes = folder("notes")
check(key(notes), "notes", "F10 before: a plain folder")
stray = folder(".git")
check(key(notes), "notes", "F10: an empty .git above it is nobody's")
write(os.path.join(stray, "stray"), "")
check(key(notes), None, "F10: one that holds a file stands (a limit)")
shutil.rmtree(stray)

# ---- the run's own hand, after its stamp: the record keeps the first key ---------------------------------------------
ROOT = os.path.join(T, "rr")


def stamped(start):
    """The keys the record holds once START is stamped again, as each start event does."""
    rc.stamp(os.getpid(), {"unattended": None, "folder": start, "key": key(start), "session": True}, root=ROOT)
    got = rc.read(root=ROOT)
    return got["keys"], got["fence_all"]


priv = folder("mono/private")
check(stamped(priv), (["mono"], False), "a plain folder of a checkout, stamped")
git("init", "-q", priv)
check((key(priv), stamped(priv)), ("mono/private", (["mono"], False)), "git init in the start folder moves no recorded key")
shutil.rmtree(ROOT)
nested = repo("umbrella/open")
check(stamped(nested), (["umbrella/open"], False), "a nested checkout, stamped")
shutil.rmtree(os.path.join(nested, ".git"))
check((key(nested), stamped(nested)), ("umbrella", (["umbrella/open"], False)), "nor does its .git removed")
shutil.rmtree(nested)
check(stamped(nested), (["umbrella/open"], False), "nor its folder removed")

# ---- the run's own repository and branch (S12) -----------------------------------------------------------------------
own = repo("own")
check(rc.start_own(own), None, "a checkout with no origin: no pair")
git("-C", own, "remote", "add", "origin", "https://github.com/o/r.git")
git("-C", own, "config", "url.https://github.com/else/where.insteadOf", "https://github.com/o/r")
git("-C", own, "checkout", "-q", "-b", "claude/a\u00a0b#1")
os.makedirs(os.path.join(own, "sub"))
PAIR = ("https://github.com/o/r.git", "claude/a\u00a0b#1")
check((rc.start_own(own), rc.start_own(os.path.join(own, "sub"))), (PAIR, PAIR), "the configured address and the branch as named")
decode, encode = os.fsdecode, os.fsencode
os.fsdecode, os.fsencode = lambda b: b.decode("latin-1"), lambda s: s.encode("latin-1")
latin = rc.start_own(own)
os.fsdecode, os.fsencode = decode, encode
check(latin, PAIR, "in a Latin-1 locale too")
git("-C", own, "commit", "-q", "--allow-empty", "-m", "x")
git("-C", own, "worktree", "add", "-q", os.path.join(T, "own-tree"), "-b", "t")
check(rc.start_own(os.path.join(T, "own-tree")), (PAIR[0], "t"), "a linked worktree: its own branch")
git("-C", own, "config", "--add", "remote.origin.url", "https://github.com/o/mirror.git")
check(rc.start_own(own), None, "an origin of two addresses: no pair")
git("-C", own, "config", "--unset", "remote.origin.url", "mirror")
check(rc.start_own(own), PAIR, "and of one again")
git("-C", own, "checkout", "-q", "--detach")
check([rc.start_own(x) for x in (own, notes, os.path.join(P, "gone"), None, "own", "/x\0y")], [None] * 6,
      "HEAD on no branch, no checkout, no folder: no pair")

# ---- the environment, and a git that does not answer -----------------------------------------------------------------
priv = folder("mono/private")
os.environ["GIT_DIR"] = os.path.join(other, ".git")
check((key(priv), rc.start_own(os.path.join(T, "own-tree"))), ("mono", (PAIR[0], "t")),
      "a GIT_DIR in the caller's environment never reaches the stamp's git")
del os.environ["GIT_DIR"]
real = os.environ["PATH"]
slow = os.path.join(T, "slow")
os.makedirs(slow)
write(os.path.join(slow, "git"), "#!/bin/sh\nsleep 60\necho late\n")   # sleep is its child, and holds its output open
os.chmod(os.path.join(slow, "git"), 0o755)
os.environ["PATH"] = slow + os.pathsep + real
looked, nearest = [], rc._nearest
rc._nearest = looked.append
t0 = time.monotonic()
check((rc.start_key(r, seconds=0.5), looked), (None, []), "a git that sleeps: no key, and the folder is not looked up after it")
rc._nearest = nearest
check(rc.start_own(os.path.join(T, "own-tree"), seconds=0.5), None, "nor a pair")
check(time.monotonic() - t0 < 30, True, "and no wait for what it started")
os.environ["PATH"] = os.path.join(T, "h")
check((rc.start_key(r), rc.start_key(notes)), (None, None), "no git on PATH: no key, in a checkout or out")
os.environ["PATH"] = real

# ---- the registry's key (probe k4) -----------------------------------------------------------------------------------
away = repo("away", under=os.path.join(T, "work"))
os.symlink(away, os.path.join(T, "to-away"))
check((key(away), key(os.path.join(T, "to-away"))), (away, away), "outside the projects folder: the real path")
os.symlink(r, os.path.join(T, "to-r"))
check(key(os.path.join(T, "to-r")), "r", "a link outside it to a checkout inside: that checkout's key")
if os.path.exists(os.path.join(P, "R")):   # a disk that takes either letter case, a Mac's
    check(key(os.path.join(P, "R", "sub")), "r", "the start folder in another letter case")

shutil.rmtree(T, ignore_errors=True)
print("\n".join(FAILS) or "ok")
sys.exit(1 if FAILS else 0)
