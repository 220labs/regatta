"""nolookup.walk: a realpath that stops at the NAS root (docs/vendor-nas-write-guard-redo-2026-12-24.md S2, S5: R3-R5, R10, R13, R15).

The generated case, over tests/lib/nas_paths.py's seeded paths, with the key and the judged folders each spelled by the
link above the root and by the real path: the walk looks nothing up at or under the root; its text is the real path
wherever the path meets no link that lies there; whether that text is inside a folder agrees with main's reading
(frozen in tests/lib/nas_main.py) and with the real path, but where a link under the root decides it; and fold/under
agree with walk. Then the edges, each once: the old walkers gone, under/fold wrappers, loops, a key whose real folder
holds the home, a missing part, a folder that cannot be searched, a long chain, a NUL byte, what is kept as typed, and
the cost of long paths and nested links beside realpath's. Prints `ok`, else each failure.

    python3 -I nolookup_walk.py [<the core's hooks dir>]
"""
import atexit
import os
import pathlib
import shutil
import signal
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "hooks"))
sys.path[:0] = [HOOKS, HERE, os.path.join(HERE, "lib")]
import nas_main  # noqa: E402
import nas_paths  # noqa: E402
import nolookup as nas  # noqa: E402
import own_config  # noqa: E402

signal.alarm(300)   # a walk that never ends stops the case, not the suite
T = tempfile.mkdtemp(prefix="nolookup-walk-")   # as made: a Mac's temp folder is itself reached by a link
atexit.register(shutil.rmtree, T, True)
CFG = os.path.join(T, "cfg")
os.makedirs(os.path.join(CFG, "lighthouse"))
ROOT = nas_paths.build(T)
REAL = os.path.realpath(os.path.join(T, "real"))
R = REAL + "/nasroot"
os.environ.update({"HOME": os.path.join(T, "real", "home"), "REGATTA_CONFIG": CFG})
own_config.own(T, "check.sh")
WALLS = ["nasroot/share/closed", "closed-local", "nasroot/share/plans", ""]
FAILS = []


def check(got, want, what):
    if got != want:
        FAILS.append("%s: got %r, want %r" % (what, got, want))


def key(path, home=None):
    """Name the root by `path` (None: no key), read afresh."""
    f = os.path.join(CFG, "lighthouse", "nas")
    if os.path.exists(f):
        os.unlink(f)
    if path:
        with open(f, "w") as out:
            out.write(path + "\n")
    os.environ["HOME"] = home or os.path.join(T, "real", "home")
    nas._ROOTS = nas._SPELLED = nas_main._ROOTS = None


def main_reads(p):
    look = nas_main.fold(p, os.path.realpath) if nas_main.under(p) else p
    return os.path.realpath(look) if look is not None else os.path.normpath(p)


def walk_reads(p):
    return nas.land(p)[0]


def real_met(spy, p):
    """Independent check: whether walking `p` as truth() does (realpath, then text-folding past a loop and re-walking)
    ever steps at or under R."""
    spy.take()
    cur, was = p, None
    for _ in range(20):
        if cur == was:
            return False
        was, parts, stepped = cur, cur.split(os.sep), None
        for i in range(2, len(parts) + 1 if "loop" in parts else 0):
            head = os.path.realpath(os.sep.join(parts[:i]))
            if sum(spy.take()[:2]):
                return True
            if os.path.islink(head):
                stepped = head
                for x in parts[i:]:
                    if x not in ("", "."):
                        stepped = os.path.dirname(stepped) if x == ".." else os.path.join(stepped, x)
                        if stepped == R or stepped.startswith(R + os.sep):
                            return True
                break
        if stepped is None:
            cur = os.path.realpath(cur)
            if sum(spy.take()[:2]):
                return True
        else:
            cur = stepped
    return False


def generated(key_by, spy, rows):
    """One key: each row's two readings against the folders in both spellings. Returns how many of main's readings looked
    under the root, so the case shows that its paths go there."""
    key(os.path.join(T, key_by, "nasroot"))
    walls = [os.path.join(T, by, w).rstrip(os.sep) for by in ("real", "lnk") for w in WALLS]
    real_walls = [nas_paths.truth(spy, w)[0] for w in walls]
    spy.take()
    main_walls, walk_walls = [main_reads(w) for w in walls], [walk_reads(w) for w in walls]
    count, looked = dict.fromkeys(("lookups", "text", "real", "lost", "gained", "fold", "under"), 0), 0
    first = {}
    for p, (true, inner), met in rows:
        spy.take()
        ours, (look, text) = walk_reads(p), nas.walk(p)
        folded, folded_r, is_under = nas.fold(p), nas.fold(p, os.path.realpath), nas.under(p)
        bad = {"lookups": sum(spy.take()[:2]), "text": not inner and (text != true or ours != true),
               "real": False, "lost": False, "gained": False,
               "fold": folded != look or folded_r != look, "under": is_under != met}
        mains = main_reads(p)
        looked += spy.take()[0] > 0
        for rw, mw, ww in zip(real_walls, main_walls, walk_walls):
            want, was, got = nas_paths.within(true, rw), nas_paths.within(mains, mw), nas_paths.within(ours, ww)
            bad["real"] |= got != want and not inner
            bad["lost"] |= was and not got and not inner
            bad["gained"] |= got and not was and not want
        for k, v in bad.items():
            count[k] += v
            if v:
                first.setdefault(k, p[len(T):])
    check(count, dict.fromkeys(count, 0), "generated, the key by %s (first: %r)" % (key_by, first))
    return looked


def best(fn, arg):
    took = []
    for _ in range(5):
        t0 = time.perf_counter()
        fn(arg)
        took.append(time.perf_counter() - t0)
    return min(took)


# ------------------------------------------------------------------ the generated case
spy = nas_paths.Spy(ROOT)
os.stat(ROOT + "/share/open/f")
os.lstat(T + "/lnk/u/L/closed/..")
check(spy.take()[:2], (2, 0), "control: a plain stat under the root, and one through links, are counted")
os.lstat(ROOT)
check(spy.take()[:2], (0, 1), "control: the root's own name is counted apart")
pathlib.Path(ROOT + "/share/open/f").is_dir()
check(spy.take()[0] > 0, True, "control: pathlib's lookups are counted")
LINK = os.path.join(T, "real", "u", "L")   # a local link into the share
os.lstat(LINK)
pathlib.Path(LINK).is_symlink()
check(spy.take()[:2], (0, 0), "control: a look at a link itself, pathlib's too, does not go where it leads")
os.lstat(LINK + os.sep)
check(spy.take()[:2], (1, 0), "control: with a slash after its name it does")
ROWS = [(p, nas_paths.truth(spy, p), real_met(spy, p)) for p in nas_paths.paths(T)]
check(len(ROWS) > 5000, True, "the seeded paths")
for by in ("real", "lnk"):
    check(generated(by, spy, ROWS) > 100, True, "control: main's reading looks under the root, the key by " + by)

# ------------------------------------------------------------------ the edges
check((hasattr(nas, "_walk"), hasattr(nas, "_spelled")), (False, False), "one walker: _walk and _spelled are gone")
key(None)
TILDE, HOME = os.path.join("~", "x"), os.path.join(REAL, "home", "x")   # the publish gate reads a spelled one as real
TILDE_IN = os.path.join("~", "..", "nasroot", "share", "x")
TILDE_PASS = os.path.join("~", "..", "nasroot", "..", "w", "r")
check(nas.walk(ROOT + "/share/x"), (ROOT + "/share/x",) * 2, "no key: every path as given")
check((nas.fold(ROOT + "/share/x"), nas.under(ROOT + "/share/x")), (ROOT + "/share/x", False), "  and fold/under match")
check(nas.land(T + "/lnk/u/L/x"), (R + "/share/x", False), "  and land is realpath")
check((nas.walk(TILDE)[0], os.path.realpath(nas.walk(TILDE)[1])), (TILDE, HOME), "  a home path expanded in the judged text alone")
check((nas.fold(TILDE), nas.under(TILDE)), (os.path.expanduser(TILDE), False), "  fold expands a home path, under is False")
key(ROOT)
os.symlink("up/..", REAL + "/up")
for name, target in (("A", "A/../u/L/../../A"), ("G1", "G2/../u/L/../../G1"), ("G2", "G1"), ("B", "B/x"), ("C", "nasroot/../C"),
                     ("V1", "V1/../V2/z"), ("V2", "V2/../V1/z"), ("Z", "loop/x"), ("Y1", "Y1/../Y2/.."),
                     ("Y2", "Y1/Y2/Y2/Y3/Y3"), ("Y3", "Y1/.."), ("Y4", "nasroot/share"),
                     ("loopgit", "loop/../repo/.git")):   # no two alike but in case
    os.symlink(target, os.path.join(REAL, name))
for i in range(12):
    os.symlink("q%d" % i, REAL + "/q%d" % i)
    os.symlink("q%d/../X%d" % (i, i + 1), REAL + "/X%d" % i)
spy.seen.clear()
spy.take()
for p, want, what in (
        ("real/up/up/u/L/x", (None, REAL + "/up/u/L/x"), "a loop whose own target goes on: 3.13's realpath reads it"),
        ("real/A/x", (None, REAL + "/A/x"), "  and through the root"),
        ("real/G1/x", (None, REAL + "/G1/x"), "  and so with a loop of two links"),
        ("real/C/x/y", (None, REAL + "/C/x/y"), "  and with one that passes the root and comes back"),
        ("real/B/../repo", (REAL + "/B/repo",) * 2, "a loop whose target goes on, never near the root: the text left"),
        ("real/Z/y", (REAL + "/loop/x/y",) * 2, "a link that leads to a loop"),
        ("real/X0/x", (REAL + "/X9/x",) * 2, "loops folded out one after the other: an end to the walking anew"),
        ("real/V1/../repo", (REAL + "/V2" + "/z" * 8 + "/repo",) * 2, "  and loops that fold out for ever, never near the root"),
        ("real/u/T/../u/M/x", (REAL + "/w/../repo/x", REAL + "/repo/x"), "a passing link met again inside another"),
        ("real/loop/x", (REAL + "/loop/x",) * 2, "a loop ends the reading of links: the text left"),
        ("real/loop/../w/r", (REAL + "/w/r",) * 2, "a loop folded out by a `..`: what is left"),
        ("real/loop/../u/L/closed", (None, R + "/share/closed"), "  and it is walked anew, into the root here"),
        ("lnk/nasroot/../loop/x", (REAL + "/loop/x",) * 2, "a loop past a passage"),
        ("lnk2/missing/a/../b", ("as given", REAL + "/missing/b"), "a missing part"),
        ("lnk/u/*/../f*", ("as given", REAL + "/u/f*"), "a wildcard off the root"),
        ("lnk/nasroot/s*/../../u/*/../S/../f*", (REAL + "/u/*/../S/../f*", REAL + "/f*"), "past a passage, as typed"),
        ("real/u/T/../u/L/../../w", (REAL + "/w", REAL + "/w"), "a passage in a link, then one by a link"),
        ("lnk2/nasroot", (None, R), "the root's own name"),
        ("real/nasroot-x", ("as given", REAL + "/nasroot-x"), "a name that starts like the root's"),
        ("lnk/u/L/../a*/../closed/./x/", (None, R + "/closed/x"), "under the root, `..` folded as it comes")):
    got = nas.walk(os.path.join(T, p))
    check(got, tuple(os.path.join(T, p) if w == "as given" else w for w in want), what)
# up to Python 3.12 realpath reads what is left past V as TO, a link into the root, below which a caller's next lookup of
# that answer would go; past Y5 it reads the loop's own rest again. land() gives the text left, which no kernel opens
os.symlink("w/r", REAL + "/K")
for name, target in (("V", "V/../K/.."), ("Y5", "Y5/x"), ("TO", "nasroot/share")):
    os.symlink(target, os.path.join(REAL, name))
spy.seen.clear()
for p, want in (("real/V/V/TO", REAL + "/V/TO"), ("real/Y5/y", REAL + "/Y5/x/y"), ("real/loop/x", REAL + "/loop/x")):
    check(nas.land(os.path.join(T, p)), (want, False), "land past a loop: the text left, " + p)
for p, want, what in (("lnk/u/L/closed/x", (R + "/share/closed/x", True), "under the root"), ("lnk/nasroot", (R, True), "the root itself"),
                      ("real/up/up/u/L/x", (REAL + "/up/u/L/x", False), "no lookup, and yet not under the root"),
                      ("lnk/u/T/r", (REAL + "/w/r", False), "through the root and out"), ("lnk/u/v", (REAL + "/u/v", False), "never near it")):
    check(nas.land(os.path.join(T, p)), want, "land: " + what)
LEFT, TEXT = nas.walk(REAL + "/Y1/Y1/Y4/Y1/..")   # up to Python 3.12 realpath folds the loop out and leaves Y4, a link into the root
check(TEXT, REAL + "/Y1/Y4", "a loop that folds out before a link into the root: the text left")
check(nas.under(REAL + "/Y1/Y1/Y4/Y1/.."), LEFT is None, "  and under is True only where that realpath would reach the root")
os.path.lexists(os.path.join(os.path.realpath(LEFT or REAL), "x"))
check(spy.take()[:2], (0, 0), "  and a lookup below realpath's answer stays off the root")
# under() is False for off-root loops even when walk()[0] differs from raw, and True where a loop reaches the root
for p in ("real/loop/x", "real/loop/./x", "real/loop//x", "real/loop/", "real/loop/../w/r",
          "lnk/loop/x", "real/Z/y", "real/B/../repo", "real/V1/../repo", "real/X0/x", "real/loopgit/config"):
    check(nas.under(os.path.join(T, p)), False, "under on an off-root loop: " + p)
check(nas.under(os.path.join("~", "..", "loop", "x")), False, "under on a home path to an off-root loop")
for p in ("real/A/x", "real/G1/x", "real/C/x/y", "real/up/up/u/L/x", "real/loop/../u/L/closed",
          "lnk/nasroot/../loop/x", "lnk/nasroot/../loop/../w/r"):
    check(nas.under(os.path.join(T, p)), True, "under on a root-reaching loop: " + p)
check(nas.walk("w/../x"), ("w/../x", "w/../x"), "a relative path is the caller's to join")
check(nas.walk(TILDE), (TILDE, HOME), "a home path: handed back as given")
check((nas.fold(TILDE), nas.under(TILDE)), (os.path.expanduser(TILDE), False), "  fold expands it, under is False")
check((nas.fold(TILDE_IN), nas.under(TILDE_IN)), (None, True), "  a home path into the root")
check((nas.fold(TILDE_PASS), nas.under(TILDE_PASS)), (REAL + "/w/r", True), "  a home path passing through the root")
check((nas.fold("w/../x"), nas.under("w/../x")), ("w/../x", False), "  fold/under on a relative path")
check((nas.fold(pathlib.Path(ROOT + "/share/x")), nas.under(pathlib.Path(ROOT + "/share/x"))), (None, True), "  fold/under on Path under the root")
check((nas.fold(pathlib.Path(TILDE)), nas.under(pathlib.Path(TILDE))), (os.path.expanduser(TILDE), False), "  fold/under on Path with home")
check(nas.walk(REAL + "/w/\0/x"), (REAL + "/w/\0/x",) * 2, "a NUL byte")
check((nas.walk(""), nas.walk(None)), (("", ""), ("", "")), "no path")
check((nas.fold(""), nas.fold(None), nas.under(""), nas.under(None)), ("", "", False, False), "  fold/under on empty or None")

os.makedirs(REAL + "/shut/in")
os.symlink(REAL + "/w", REAL + "/shut/in/lk")
for i in range(60):   # chains longer than a kernel follows
    os.symlink("in%d" % (i - 1) if i else ROOT + "/share", REAL + "/in%d" % i)
    os.symlink("off%d" % (i - 1) if i else "w", REAL + "/off%d" % i)
spy.seen.clear()
os.chmod(REAL + "/shut", 0)
check(nas.walk(REAL + "/shut/in/lk/r"), (REAL + "/shut/in/lk/r", os.path.realpath(REAL + "/shut/in/lk/r")),
      "a folder that cannot be searched: realpath's answer")
os.chmod(REAL + "/shut", 0o755)
check(nas.walk(REAL + "/in59/closed/x"), (None, R + "/share/closed/x"), "a chain of 60 links into the root")
check(nas.walk(REAL + "/off59/r"), (REAL + "/off59/r", REAL + "/w/r"), "a chain of 60 links off it")
check(spy.take()[:2], (0, 0), "the edges look nothing up at or under the root")
spy.off()

# ------------------------------------------------------------------ a root that is or holds the home (R15)
os.makedirs(REAL + "/hold/me")
os.symlink("real/hold/me", T + "/me")
for root, home, what in ((T + "/lnk/hold", REAL + "/hold/me", "holds the home, by a link above the root"),
                         (REAL + "/hold", T + "/me", "holds the home, by the home's own link"),
                         (T + "/lnk/hold/me", REAL + "/hold/me", "is the home")):
    key(root, home)
    check((nas.roots(), nas.walk(root + "/x")), ([root], (root + "/x", root + "/x")), "a key whose real folder " + what)
key(REAL + "/hold/m", T + "/me")
check(nas.walk(REAL + "/hold/m/x"), (None, REAL + "/hold/m/x"), "  a folder beside the home stays a root")

# ------------------------------------------------------------------ a key with a `..` after a link: the kernel's root
os.makedirs(REAL + "/vol/deep")
os.makedirs(REAL + "/vol/nas/share")
os.symlink("vol/deep", REAL + "/lk")
CFG_LINK, HOLD = os.path.join(REAL, "vol", "cfglink"), nas_paths.Spy(REAL + "/vol/nas")
for typed in ("/lk/../nas", "/lk/../nas/./", "/lk/../nas/share/..", "/lk/../nas/a/b/../../"):
    key(REAL + typed)
    HOLD.take()
    for p in ("/lk/../nas/share/x", "/vol/nas/share/x"):
        check(nas.walk(REAL + p), (None, REAL + "/vol/nas/share/x"), "the key %s, the path %s" % (typed, p))
    check(HOLD.take()[:2], (0, 0), "  and nothing looked up at or under that root")
key(None)
os.symlink("../../real/vol/nas", os.path.join(CFG, "lighthouse", "nas"))   # a link for a key, read from its real folder
os.symlink(CFG, CFG_LINK)
os.environ["REGATTA_CONFIG"] = CFG_LINK
check(nas.walk(REAL + "/vol/nas/share/x"), (None, REAL + "/vol/nas/share/x"), "a relative link for a key, its config dir linked")
HOLD.off()
os.environ["REGATTA_CONFIG"] = CFG
key(REAL + "/vol/nas/deep/..")
check(nas.walk(REAL + "/vol/nas/x")[0], None, "a key that ends in `..`: the text roots() folds")

# ------------------------------------------------------------------ the cost (R5)
key(ROOT)
os.symlink("nasroot/../w", REAL + "/n")
passes = 780
nas.walk(REAL)   # the root is resolved before a link is counted
try:
    os.symlink("n/../" * passes + "w", REAL + "/probe")
except OSError:   # a Mac's link holds 1,023 bytes
    passes = 190
for i in range(40):   # each link names the one before it twice, or passes through the root at every step
    os.symlink("d%d/../d%d" % (i - 1, i - 1) if i else "w", REAL + "/d%d" % i)
    os.symlink(("e%d/../" % (i - 1) if i else "") + "n/../" * passes + "w", REAL + "/e%d" % i)
    os.symlink(("far%d/" % (i - 1) if i else "w/") + "x/" * (1900 if passes == 780 else 400), REAL + "/far%d" % i)
LONG = R + "/s/../../u"
LONG += "/v/.." * ((4000 - len(LONG)) // 5) + "/f"
for p, links, most, what in ((LONG, 0, 5, "a path of 4,000 bytes"), (REAL + "/d39/r", 40, 5, "links nested 40 deep"),
                             (REAL + "/e39/r", 41, 5, "links nested 40 deep, %d passages each" % passes),
                             (REAL + "/far39/r", 40, 2, "links that lead far past the text a kernel takes")):
    read, asked, readlink = [], [], os.readlink
    os.readlink = lambda f: (asked.append(len(f)), readlink(f), read.append(f))[1]   # a read that raised was of no link
    nas.walk(p)
    os.readlink = readlink
    check((len(read), max(asked) < 4096), (links, True), what + ": each link read once, no text too long to be one")
    ours, theirs = best(nas.walk, p), best(os.path.realpath, p)
    check(ours < most * theirs + 0.05, True, "%s: %.3f s, realpath %.3f s" % (what, ours, theirs))

print("\n".join(FAILS) or "ok")
sys.exit(1 if FAILS else 0)
