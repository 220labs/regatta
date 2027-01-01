"""Shape suite for jev.named() (docs/jev-gates-split-2026-12-21.md S4, rows 01-52).

Builds real git repositories, linked worktrees, bare layouts, submodules, separate git dirs,
symlinks and forged .git entries under a scratch temp root and verifies label, keys, names,
mount-safe readlink lookup, NUL/unencodable rejection and symlink loops. Prints `ok`, else fails.

    python3 -I jev_named.py <modules/regatta>
"""
import atexit
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MOD = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else str(Path(__file__).resolve().parents[1])
T = os.path.realpath(tempfile.mkdtemp(prefix="jev-named-"))
atexit.register(shutil.rmtree, T, ignore_errors=True)
# A vendor's permitted temp root can itself be a Git harness. Model an isolated temp root:
# only its enclosing .git entries are absent; every fixture lookup and permission stays real.
outer_git, ancestor = set(), os.path.dirname(T)
while True:
    outer_git.add(os.path.join(ancestor, ".git"))
    parent = os.path.dirname(ancestor)
    if parent == ancestor: break
    ancestor = parent


def isolated_lookup(fn):
    def lookup(path, *args, **kwargs):
        if isinstance(path, (str, os.PathLike)) and os.fspath(path) in outer_git:
            raise FileNotFoundError(2, "outside fixture", path)
        return fn(path, *args, **kwargs)
    return lookup


os.stat, os.lstat = isolated_lookup(os.stat), isolated_lookup(os.lstat)
H, CFG = os.path.join(T, "acct-h"), os.path.join(T, "cfg")
os.makedirs(H)
os.makedirs(os.path.join(CFG, "regatta"))
os.environ.update({"HOME": H, "REGATTA_CONFIG": CFG})
for k in list(os.environ):
    if k.startswith(("GIT_", "CLAUDE", "DISPATCH_", "JEV_", "TYPESAFE_", "REGATTA_UNATTENDED")):
        del os.environ[k]

sys.path.insert(0, os.path.join(MOD, "tests"))
import own_config  # noqa: E402

own_config.own(T, "check.sh")
sys.path.insert(0, os.path.join(MOD, "hooks"))
import common  # noqa: E402

jev = common.load_source("jev", os.path.join(MOD, "bin", "jev"))
P = os.path.join(H, "projects")
os.makedirs(P)
common.PROJECTS = Path(P)
jev.common.PROJECTS = Path(P)

WT = os.path.join(".claude", "worktrees")
ENV = {"PATH": os.environ["PATH"], "HOME": H, "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1"}
FAILS = []


def check(cond, what):
    if not cond:
        FAILS.append(what)


def git(*args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "gc.auto=0",
         "-c", "maintenance.auto=false", "-c", "protocol.file.allow=always", *args],
        env=ENV, check=True, capture_output=True, stdin=subprocess.DEVNULL,
    )


def mkrepo(path, commit=True):
    os.makedirs(path, exist_ok=True)
    git("init", "-q", "-b", "main", path)
    if commit:
        git("-C", path, "commit", "-q", "--allow-empty", "-m", "init")
    return path


def wfile(path, text="x\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


# ---- fixture tree covering rows 01-52 ---------------------------------------------------------------
r_open = mkrepo(os.path.join(P, "open"))
os.makedirs(os.path.join(r_open, "sub"))
r_app = mkrepo(os.path.join(P, "org", "app"))
r_client_secret = mkrepo(os.path.join(P, "client", "secret"))
r_client_site = mkrepo(os.path.join(P, "client", "site"))
r_220_site = mkrepo(os.path.join(P, "220labs", "site"))
r_unlisted = mkrepo(os.path.join(P, "unlisted"))
r_open_nested = mkrepo(os.path.join(r_open, "nested"))
r_open_wt = os.path.join(r_open, WT, "t")
git("-C", r_open, "worktree", "add", "-q", r_open_wt, "-b", "wt-t")
r_open_wt_nested = mkrepo(os.path.join(r_open_wt, "nested"))
r_secret_wt = os.path.join(T, "secret-wt")
git("-C", r_client_secret, "worktree", "add", "-q", r_secret_wt, "-b", "wt-s")
r_open_wt_in = os.path.join(P, "open-wt")
git("-C", r_open, "worktree", "add", "-q", r_open_wt_in, "-b", "wt-in")
r_open_wt_out = os.path.join(T, "open-wt-out")
git("-C", r_open, "worktree", "add", "-q", r_open_wt_out, "-b", "wt-out")

# Linked checkouts: confidential org/demo (12, 13), open linked (14), guarded mynotes (15, 16)
r_demo_real = mkrepo(os.path.join(T, "elsewhere", "demo"))
wfile(os.path.join(r_demo_real, "state.txt"))
os.symlink(r_demo_real, os.path.join(P, "org", "demo"))
r_linked_real = mkrepo(os.path.join(T, "elsewhere", "linked-real"))
os.symlink(r_linked_real, os.path.join(P, "linked"))
r_notes_real = mkrepo(os.path.join(T, "vault", "notes"))
wfile(os.path.join(r_notes_real, "x.md"))
os.symlink(r_notes_real, os.path.join(P, "mynotes"))

# Plain folders (17-20) and state links (22, 23, 31)
f_client_plain = wfile(os.path.join(P, "client", "new-folder", "notes.json"))
f_open_plain = wfile(os.path.join(P, "newthing", "notes.json"))
f_unreg_state = wfile(os.path.join(r_unlisted, "state.json"))
f_conf_state = wfile(os.path.join(r_client_secret, "state.json"))
link_unreg = os.path.join(r_open, "link-unreg.json")
os.symlink(f_unreg_state, link_unreg)
link_conf = os.path.join(r_open, "link-conf.json")
os.symlink(f_conf_state, link_conf)
f_outside_plain = wfile(os.path.join(T, "plain", "state.json"))
r_outside = mkrepo(os.path.join(T, "outside-clone"))
wfile(os.path.join(r_outside, "f.json"))
link_ext = os.path.join(r_open, "ext-link")
os.symlink(r_outside, link_ext)
r_srv_secret = mkrepo(os.path.join(T, "srv", "secret"))

# Bare layout (26), projects via link (27), submodule (28), separate git dir (32), abs key (33)
r_bare = os.path.join(P, "bare")
os.makedirs(r_bare)
git("clone", "-q", "--bare", r_open, os.path.join(r_bare, ".bare"))
wfile(os.path.join(r_bare, ".git"), "gitdir: ./.bare\n")
git("-C", r_bare, "worktree", "add", "-q", "-b", "wt-bare", os.path.join(r_bare, "main"))
r_bare_main = os.path.join(r_bare, "main")
proj_link = os.path.join(T, "proj-link")
os.symlink(P, proj_link)
r_sub_src = mkrepo(os.path.join(T, "sub-src"))
git("-C", r_open, "submodule", "-q", "add", r_sub_src, "vendor/sub")
r_sub = os.path.join(r_open, "vendor", "sub")
r_sep = os.path.join(P, "sep")
git("init", "-q", "--separate-git-dir", os.path.join(T, "sep-git"), r_sep)
r_abs = mkrepo(os.path.join(T, "abs-repo"))
os.makedirs(os.path.join(r_abs, "sub"))
r_abs_link = os.path.join(T, "abs-link")
os.symlink(r_abs, r_abs_link)

# Forged .git (42), .git symlink (43), nested in confidential (44)
r_forged = os.path.join(P, "forged")
os.makedirs(r_forged)
wfile(os.path.join(r_forged, ".git"), "gitdir: %s\n" % os.path.join(r_open, ".git", "worktrees", "t"))
r_forged_local = os.path.join(P, "forged-local")
os.makedirs(os.path.join(r_forged_local, "fake-wt"))
wfile(os.path.join(r_forged_local, ".git"), "gitdir: ./fake-wt\n")
wfile(os.path.join(r_forged_local, "fake-wt", "commondir"), os.path.join(r_open, ".git") + "\n")
wfile(os.path.join(r_forged_local, "fake-wt", "gitdir"), os.path.join(r_forged_local, ".git") + "\n")
r_gitlink = os.path.join(P, "gitlink")
os.makedirs(r_gitlink)
os.symlink(os.path.join(r_open, ".git"), os.path.join(r_gitlink, ".git"))
r_gitlink_wt = os.path.join(P, "gitlink-wt")
os.makedirs(r_gitlink_wt)
os.symlink(os.path.join(r_open_wt, ".git"), os.path.join(r_gitlink_wt, ".git"))
r_conf_nested = mkrepo(os.path.join(r_client_secret, "nested"))

# Guarded & exact-key confidential agent worktrees (47-51)
r_notes_proj = mkrepo(os.path.join(P, "notes"))
r_notes_wt = os.path.join(r_notes_proj, WT, "t")
git("-C", r_notes_proj, "worktree", "add", "-q", r_notes_wt, "-b", "wt-n")
r_notes_wt_nested = mkrepo(os.path.join(r_notes_wt, "nested"))
r_notes_wt_gone = os.path.join(r_notes_proj, WT, "gone")
git("-C", r_notes_proj, "worktree", "add", "-q", r_notes_wt_gone, "-b", "wt-ng")
shutil.rmtree(os.path.join(r_notes_proj, ".git", "worktrees", "gone"))
r_notes_out = mkrepo(os.path.join(T, "out-tree", "notes"))
r_notes_out_wt = os.path.join(r_notes_out, WT, "t")
git("-C", r_notes_out, "worktree", "add", "-q", r_notes_out_wt, "-b", "wt-no")
r_notes_out_nested = mkrepo(os.path.join(r_notes_out_wt, "nested"))
r_exact = mkrepo(os.path.join(P, "exact", "priv"))
r_exact_wt = os.path.join(r_exact, WT, "t")
git("-C", r_exact, "worktree", "add", "-q", r_exact_wt, "-b", "wt-e")
r_exact_wt_nested = mkrepo(os.path.join(r_exact_wt, "nested"))
r_exact_wt_gone = os.path.join(r_exact, WT, "gone")
git("-C", r_exact, "worktree", "add", "-q", r_exact_wt_gone, "-b", "wt-eg")
shutil.rmtree(os.path.join(r_exact, ".git", "worktrees", "gone"))

# Mount-safety link target (key linked elsewhere) & case-mismatch key
away_dir = os.path.join(T, "elsewhere", "other", "deep", "repo")
os.makedirs(away_dir)
os.symlink(away_dir, os.path.join(P, "away"))
os.symlink(os.path.relpath(away_dir, P), os.path.join(P, "away-rel"))
check(os.path.isdir(os.path.join(P, "away-rel")), "away-rel must resolve to a live directory")

REG = {"repos": {
    "open": {}, "org/app": {}, "org/demo": {}, "client/secret": {}, "220labs/site": {},
    "linked": {}, "mynotes": {}, "sep": {}, "bare": {}, "exact/priv": {}, "notes": {},
    "away": {}, "away-rel": {}, "Open": {}, r_abs: {},
}}


def expect(row, src, label, keys, must_have=(), must_lack=(), unknown=False, from_cwd=False, reg=REG):
    got = jev.named(src, reg=reg, from_cwd=from_cwd)
    tag = "row %s (%r)" % (row, src)
    check(got.label == label, "%s label: got %r want %r" % (tag, got.label, label))
    check(got.keys == tuple(keys), "%s keys: got %r want %r" % (tag, got.keys, tuple(keys)))
    check(got.unknown is unknown, "%s unknown: got %r want %r" % (tag, got.unknown, unknown))
    for n in must_have:
        check(n in got.names, "%s missing name %r in %r" % (tag, n, got.names))
    for n in must_lack:
        check(n not in got.names, "%s unexpected name %r in %r" % (tag, n, got.names))
    return got


# ---- rows 01-52 -------------------------------------------------------------------------------------
expect("01", r_open, "open", ("open",), ("open",))
expect("02", os.path.join(r_open, "sub"), "open", ("open",), ("open",), ("sub",))
expect("03", r_app, "org/app", ("org/app",), ("org/app", "app"))
expect("04", r_client_site, "client/site", (), ("client/site", "site"))
expect("05", r_unlisted, "unlisted", (), ("unlisted",))
expect("06", r_open_nested, "open/nested", (), ("open/nested", "nested"))
expect("07", r_open_wt, "open", ("open",), ("open",), ("t",))
expect("08", r_open_wt_nested, "open/%s/t/nested" % WT, (), ("open/%s/t/nested" % WT, "nested", "open"))
expect("09", r_secret_wt, "client/secret", ("client/secret",), ("client/secret", "secret", "secret-wt"))
expect("10", r_open_wt_in, "open", ("open",), ("open", "open-wt"))
expect("11", r_open_wt_out, "open", ("open",), ("open", "open-wt-out"))

cwd0 = os.getcwd()
try:
    os.chdir(os.path.join(P, "org", "demo"))
    expect("12", "./state.txt", "org/demo", ("org/demo",), ("org/demo", "demo"))
    os.chdir(os.path.join(P, "mynotes"))
    expect("15", "./x.md", "mynotes", ("mynotes",), ("mynotes", "notes"))
finally:
    os.chdir(cwd0)
expect("13", os.path.join(P, "org", "demo", "state.txt"), "org/demo", ("org/demo",), ("org/demo", "demo"))
expect("14", os.path.join(P, "linked"), "linked", ("linked",), ("linked", "linked-real"))
expect("14b", r_linked_real, "linked", ("linked",), ("linked", "linked-real"))
expect("16", os.path.join(P, "mynotes", "x.md"), "mynotes", ("mynotes",), ("mynotes", "notes"))
expect("17", f_client_plain, "client/new-folder", (), ("client/new-folder", "client/new-folder/notes.json"))
expect("18", f_open_plain, "newthing", (), ("newthing", "newthing/notes.json"))

# Rows 19-21 and 52: .git in HOME or PROJECTS
for gparent in (H, P):
    dg = os.path.join(gparent, ".git")
    os.mkdir(dg)
    try:
        expect("19-%s" % os.path.basename(gparent), f_client_plain, "client/new-folder", (), ("client/new-folder",))
        expect("20-%s" % os.path.basename(gparent), f_open_plain, "newthing", (), ("newthing",))
        expect("21-%s" % os.path.basename(gparent), r_open, "open", ("open",), ("open",))
        if gparent == H:
            f_home = wfile(os.path.join(H, "notes.json"))
            n52 = expect("52", f_home, "acct-h", (), ("acct-h",))
            check(n52.checkout == H, "row 52 checkout should be HOME")
    finally:
        os.rmdir(dg)

expect("22", link_unreg, "unlisted", (), ("unlisted",))
expect("23", link_conf, "client/secret", ("client/secret",), ("client/secret", "secret"))
n24 = expect("24", f_outside_plain, "state.json", (), (f_outside_plain, "state.json"))
check(n24.checkout is None and not n24.under_projects, "row 24 outside projects and git")
expect("25", os.path.dirname(f_outside_plain), None, (), unknown=True, from_cwd=True)
expect("26", r_bare_main, "bare", ("bare",), ("bare", "main"))
expect("26b", r_bare, "bare", ("bare",), ("bare",))
expect("27", os.path.join(proj_link, "open"), "open", ("open",), ("open",))
expect("28", r_sub, "open/vendor/sub", (), ("open/vendor/sub", "sub"))
expect("29", r_srv_secret, "secret", (), ("secret",))
expect("30", r_outside, "outside-clone", (), ("outside-clone",))
expect("31", os.path.join(link_ext, "f.json"), "outside-clone", (), ("outside-clone",))
expect("32", r_sep, "sep", ("sep",), ("sep",))
expect("33", os.path.join(r_abs, "sub"), "abs-repo", (r_abs,), (r_abs, "abs-repo"))
expect("34", "app", "app", (), ("app",))
expect("35", "Org/App", "org/app", ("org/app",), ("org/app", "Org/App", "app"))
expect("36", "nosuch", "nosuch", (), ("nosuch",))
expect("37", "/qxci/projects/org/app", "org/app", ("org/app",), ("org/app", "app"))
expect("38", "/qxci/projects/client/unlisted", "client/unlisted", (), ("client/unlisted", "unlisted"))
expect("39", "/qxci/projects/open/%s/t" % WT, "open", ("open",), ("open",))
expect("40", "/qxci/projects/open/%s/t/nested" % WT, "open/%s/t/nested" % WT, (), ("open/%s/t/nested" % WT, "open", "nested"))
expect("41", "/qxci/elsewhere/foo", "foo", (), ("/qxci/elsewhere/foo", "foo"))
expect("42", r_forged, "forged", (), ("forged",))
expect("42b", r_forged_local, "forged-local", (), ("forged-local",))
expect("43", r_gitlink, "gitlink", (), ("gitlink",))
expect("43b", r_gitlink_wt, "gitlink-wt", (), ("gitlink-wt",))
expect("44", r_conf_nested, "client/secret/nested", (), ("client/secret/nested", "nested"))
expect("45", "/qxci/projects/notes/sub", "notes/sub", (), ("/qxci/projects/notes/sub", "notes/sub", "sub"))
expect("46", "/qxci/elsewhere/notes/sub", "sub", (), ("/qxci/elsewhere/notes/sub", "sub"))
expect("47", r_notes_wt_nested, "notes/%s/t/nested" % WT, (), ("notes/%s/t/nested" % WT, "nested", "notes"))
expect("48", r_notes_out_nested, "nested", (), ("nested", "notes"))
expect("49", r_exact_wt_nested, "exact/priv/%s/t/nested" % WT, (), ("exact/priv/%s/t/nested" % WT, "nested", "exact/priv", "priv"))
expect("50", r_exact_wt_gone, "exact/priv/%s/gone" % WT, (), ("exact/priv/%s/gone" % WT, "exact/priv", "priv"))
expect("51", r_notes_wt_gone, "notes/%s/gone" % WT, (), ("notes/%s/gone" % WT, "notes"))

# ---- extra invariants: readlink bound, NUL/surrogates, loops, peer dotdot, case, no registry --------
seen_links = []
orig_readlink = os.readlink


def spy_readlink(p):
    seen_links.append(p)
    return orig_readlink(p)


os.readlink = spy_readlink
try:
    for away_key in ("away", "away-rel"):
        seen_links.clear()
        check(not jev._key_resolves_to(away_key, r_open, P), "away key %s must not match open" % away_key)
        past = [p for p in seen_links if p != os.path.join(P, away_key) and not r_open.startswith(p.rstrip("/") + "/") and p != r_open]
        check(len(past) == 1 and os.path.isdir(past[0]), "away key %s read %d live parts off target: %r" % (away_key, len(past), past))
        check(all("deep" not in p and "repo" not in p for p in seen_links), "away key %s descended past link: %r" % (away_key, seen_links))
finally:
    os.readlink = orig_readlink

for bad in (None, "", "   ", "?", 7, "/", "//", "///", "/.", "/..", "/qxci/..", "//qxci/..", "//a/b/../..",
            "/qxci/projects/open\x00x", "/qxci/projects/open\ud800x", P, "/qxci/projects"):
    got = jev.named(bad, reg=REG)
    check(got.unknown and got.label is None and got.keys == (), "bad/unknown %r: %r" % (bad, got))
check(jev._real("/qxci/projects/odd-\udcff", resolve=False) is not None, "surrogateescape non-UTF-8 byte must pass fsencode")

loop_a, loop_b = os.path.join(P, "loop-a"), os.path.join(P, "loop-b")
os.symlink(loop_b, loop_a)
os.symlink(loop_a, loop_b)
for lp in (loop_a, os.path.join(loop_a, "x.txt")):
    got = jev.named(lp, reg=REG)
    check(got.unknown and got.keys == (), "symlink loop %r: %r" % (lp, got))

# Non-searchable nested git dir fails closed (EACCES) instead of climbing to enclosing open repo
if os.geteuid() != 0:
    locked = mkrepo(os.path.join(r_open, "locked-nested"))
    wfile(os.path.join(locked, "x.txt"))
    os.chmod(locked, 0)
    try:
        for lp in (locked, os.path.join(locked, "x.txt")):
            got = jev.named(lp, reg=REG)
            check(got.unknown and got.keys == (), "EACCES nested repo %r: %r" % (lp, got))
    finally:
        os.chmod(locked, 0o755)

# Relative .. past symlink, symlink loop via .., removed cwd, and relative HOME
os.makedirs(os.path.join(r_client_secret, "sub"), exist_ok=True)
os.makedirs(os.path.join(r_notes_real, "sub"), exist_ok=True)
wfile(os.path.join(r_notes_real, "note.txt"))
os.symlink(os.path.join(r_client_secret, "sub"), os.path.join(r_open, "slink"))
os.symlink(os.path.join(r_notes_real, "sub"), os.path.join(r_open, "nlink"))
os.symlink(loop_a, os.path.join(r_open, "llink"))
try:
    os.chdir(r_open)
    expect("rel-slink-file", "./slink/../state.json", "client/secret", ("client/secret",), ("client/secret", "secret"))
    expect("rel-slink-dir", "./slink/..", "client/secret", ("client/secret",), ("client/secret", "secret"))
    expect("rel-nlink-file", "./nlink/../note.txt", "mynotes", ("mynotes",), ("mynotes", "notes"))
    got = jev.named("./llink/..", reg=REG)
    check(got.unknown and got.keys == (), "rel loop/.. must be unknown: %r" % (got,))
    gone_cwd = os.path.join(T, "gone-cwd")
    os.mkdir(gone_cwd)
    os.chdir(gone_cwd)
    os.rmdir(gone_cwd)
    check(jev.named(".", reg=REG).unknown, "removed cwd must return unknown")
    os.chdir(P)
    old_home = os.environ["HOME"]
    os.symlink(P, os.path.join(P, "rel-h"))
    try:
        for bad_home in ("rel-h", "", None):
            if bad_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = bad_home
            for tp in ("~", "~" + "/projects/open", "~" + "/open", "~" + "/tmp", "~" + r_open):
                got = jev.named(tp, reg=REG)
                check(got.unknown and got.label is None and got.keys == (),
                      "HOME=%r tilde %r must be unknown: %r" % (bad_home, tp, got))
    finally:
        os.environ["HOME"] = old_home
finally:
    os.chdir(cwd0)

# Nonexistent from_cwd and trailing-slash dangling symlink
check(jev.named("/qxci/elsewhere/gone", reg=REG, from_cwd=True).unknown, "nonexistent from_cwd must be unknown")
os.symlink("/nonexistent/secret-target", os.path.join(P, "linked-dang"))
reg_dang = {"repos": dict(REG["repos"], **{"linked-dang": {}})}
for dpath in (os.path.join(P, "linked-dang"), os.path.join(P, "linked-dang") + "/"):
    check(jev.named(dpath, reg=reg_dang).keys == (), "dangling symlink %r must stay unregistered" % dpath)

# Hardlinked .git file and symlinked worktree back-pointers cannot forge a registered checkout
r_hard = os.path.join(P, "hardgit")
os.makedirs(r_hard)
os.link(os.path.join(r_open_wt, ".git"), os.path.join(r_hard, ".git"))
try:
    expect("hardgit", r_hard, "hardgit", (), ("hardgit",))
finally:
    os.unlink(os.path.join(r_hard, ".git"))

r_wt_symgit = os.path.join(T, "open-wt-symgit")
git("-C", r_open, "worktree", "add", "-q", r_wt_symgit, "-b", "wt-symgit")
r_forged_sg = os.path.join(P, "unlisted-forged-git")
os.makedirs(r_forged_sg)
wfile(os.path.join(r_forged_sg, ".git"), "gitdir: %s\n" % os.path.join(r_open, ".git", "worktrees", "open-wt-symgit"))
os.unlink(os.path.join(r_wt_symgit, ".git"))
os.symlink(os.path.join(r_forged_sg, ".git"), os.path.join(r_wt_symgit, ".git"))
n_fsg = expect("forged-symgit", r_forged_sg, "unlisted-forged-git", (), ("unlisted-forged-git",))
check(n_fsg.checkout == r_forged_sg, "forged-symgit checkout must be itself: %r" % (n_fsg,))

r_wt_symdir = os.path.join(T, "open-wt-symdir")
git("-C", r_open, "worktree", "add", "-q", r_wt_symdir, "-b", "wt-symdir")
r_forged_sd = os.path.join(P, "unlisted-forged-dir")
os.makedirs(r_forged_sd)
wfile(os.path.join(r_forged_sd, ".git"), "gitdir: %s\n" % os.path.join(r_open, ".git", "worktrees", "open-wt-symdir"))
shutil.rmtree(r_wt_symdir)
os.symlink(r_forged_sd, r_wt_symdir)
n_fsd = expect("forged-symdir", r_forged_sd, "unlisted-forged-dir", (), ("unlisted-forged-dir",))
check(n_fsd.checkout == r_forged_sd, "forged-symdir checkout must be itself: %r" % (n_fsd,))

# Symlinked confidential checkouts & given PROJECTS-relative names (plus open-sibling control)
expect("03-no-group", r_app, "org/app", ("org/app",), ("org/app", "app"), ("org",))
r_demo_nested = mkrepo(os.path.join(r_demo_real, "nested"))
os.makedirs(os.path.join(r_demo_real, "sub"), exist_ok=True)
expect("sym-demo-nested", os.path.join(P, "org", "demo", "nested"), "nested", (), ("org/demo", "org/demo/nested", "demo", "nested"))
expect("sym-demo-dotdot", os.path.join(P, "org", "demo", "sub", "..", "nested"), "nested", (), ("org/demo", "org/demo/nested", "demo", "nested"))
r_demo_wt = os.path.join(r_demo_real, WT, "t")
git("-C", r_demo_real, "worktree", "add", "-q", r_demo_wt, "-b", "wt-d")
expect("sym-demo-wt-phys", mkrepo(os.path.join(r_demo_wt, "nested")), "nested", (), ("org/demo", "demo", "nested"))
r_foo_real = mkrepo(os.path.join(T, "elsewhere", "foo"))
r_foo_wt = os.path.join(r_foo_real, WT, "t")
git("-C", r_foo_real, "worktree", "add", "-q", r_foo_wt, "-b", "wt-f")
mkrepo(os.path.join(r_foo_wt, "nested"))
os.makedirs(os.path.join(r_foo_wt, "nested", "sub"), exist_ok=True)
os.makedirs(os.path.join(r_foo_wt, "sub"), exist_ok=True)
os.symlink(r_foo_real, os.path.join(P, "client", "linked-repo"))
expect("sym-client-wt", os.path.join(P, "client", "linked-repo", WT, "t", "nested"), "nested", (), ("client/linked-repo", "nested"))
expect("sym-client-wt-dd1", os.path.join(P, "client", "linked-repo", WT, "t", "nested", "sub", ".."), "nested", (), ("client/linked-repo", "linked-repo", "nested"))
expect("sym-client-wt-dd2", os.path.join(P, "client", "linked-repo", WT, "t", "sub", "..", "nested"), "nested", (), ("client/linked-repo", "linked-repo", "nested"))
r_bar_real = mkrepo(os.path.join(T, "elsewhere", "bar"))
os.makedirs(os.path.join(r_bar_real, "sub"), exist_ok=True)
os.symlink(r_bar_real, os.path.join(P, "client", "unlisted-link"))
os.symlink(r_bar_real, os.path.join(P, "client", "secret-link"))
expect("sym-client-unlisted", os.path.join(P, "client", "unlisted-link"), "bar", (), ("client/unlisted-link", "unlisted-link", "bar"))
expect("sym-client-unlisted-dd", os.path.join(P, "client", "unlisted-link", "sub", ".."), "bar", (), ("client/unlisted-link", "unlisted-link", "bar"))
expect("sym-secret-link", os.path.join(P, "client", "secret-link"), "bar", (), ("client/secret-link", "secret-link", "bar"))
wfile(os.path.join(r_open, "state.json"))
to_open = os.path.join(r_client_secret, "to-open.json")
os.symlink(os.path.join(r_open, "state.json"), to_open)
expect("sym-conf-to-open", to_open, "open", ("open",), ("client/secret", "client/secret/to-open.json", "secret", "open"))
plain_conf_link = os.path.join(P, "client", "plain-conf", "to-open.json")
os.makedirs(os.path.dirname(plain_conf_link), exist_ok=True)
os.symlink(os.path.join(r_open, "state.json"), plain_conf_link)
expect("sym-plain-conf-to-open", plain_conf_link, "open", ("open",), ("client/plain-conf", "plain-conf", "client/plain-conf/to-open.json", "open"))

# Enclosing .git on real and relative .. paths + no topic leak on agent worktree children
r_exact_nested = mkrepo(os.path.join(r_exact, "nested"))
wfile(os.path.join(r_exact_nested, "f.txt"))
os.makedirs(os.path.join(r_exact_nested, "sub"), exist_ok=True)
os.makedirs(os.path.join(r_exact, "sub"), exist_ok=True)
shortcut_nested = os.path.join(T, "shortcut")
os.symlink(r_exact_nested, shortcut_nested)
to_nested = os.path.join(r_open, "to-nested")
os.symlink(r_exact_nested, to_nested)
elink_exact = os.path.join(r_open, "elink")
os.symlink(os.path.join(r_exact, "sub"), elink_exact)
expect("sym-shortcut-nested", shortcut_nested, "exact/priv/nested", (), ("exact/priv", "priv", "exact/priv/nested", "nested"))
expect("sym-open-to-nested", to_nested, "exact/priv/nested", (), ("exact/priv", "priv", "exact/priv/nested", "nested"))
expect("sym-elink-nested", os.path.join(elink_exact, "..", "nested"), "exact/priv/nested", (), ("exact/priv", "priv", "exact/priv/nested", "nested"))
expect("exact-nested-dd", os.path.join(r_exact_nested, "sub", ".."), "exact/priv/nested", (), ("exact/priv", "priv", "exact/priv/nested", "nested"))
try:
    os.chdir(os.path.join(r_client_secret, "sub"))
    expect("rel-conf-to-open", "../to-open.json", "open", ("open",), ("client/secret", "client/secret/to-open.json", "secret", "open"))
    os.chdir(r_client_secret)
    expect("rel-client-unlisted", "../unlisted-link", "bar", (), ("client/unlisted-link", "unlisted-link", "bar"))
    os.chdir(os.path.join(r_exact_nested, "sub"))
    expect("rel-exact-dd", "..", "exact/priv/nested", (), ("exact/priv", "priv", "exact/priv/nested", "nested"))
    expect("rel-exact-file", "../f.txt", "exact/priv/nested", (), ("exact/priv", "priv", "exact/priv/nested", "nested"))
finally:
    os.chdir(cwd0)
f_open_wt_child = wfile(os.path.join(r_open_wt, "sub", "f.py"))
expect("wt-child-no-topic", f_open_wt_child, "open", ("open",), ("open",), ("t",))
r_open_wt_sec = os.path.join(r_open, WT, "secret")
git("-C", r_open, "worktree", "add", "-q", r_open_wt_sec, "-b", "wt-open-sec")
f_open_wt_sec_child = wfile(os.path.join(r_open_wt_sec, "sub", "f.py"))
expect("wt-sec-root", r_open_wt_sec, "open", ("open",), ("open",), ("secret",))
expect("wt-sec-child", f_open_wt_sec_child, "open", ("open",), ("open",), ("secret",))

# Case-insensitive FS (macOS APFS): keep confidential names, R2 ceiling, and worktree verification
if os.path.exists(os.path.join(H, "PROJECTS")):
    check(jev.named(os.path.join(H, "PROJECTS"), reg=REG).unknown, "uppercase PROJECTS must be unknown")
    expect("apfs-04", os.path.join(H, "PROJECTS", "client", "site"), "client/site", (), ("client/site", "site"))
    expect("apfs-09", os.path.join(T, "SECRET-WT"), "client/secret", ("client/secret",), ("client/secret", "secret"))
    expect("apfs-44", os.path.join(H, "PROJECTS", "client", "secret", "nested"), "client/secret/nested", (), ("client/secret/nested", "client/secret"))
    dg = os.path.join(H, ".git")
    os.mkdir(dg)
    try:
        expect("apfs-19", os.path.join(H, "PROJECTS", "client", "new-folder", "notes.json"), "client/new-folder", (), ("client/new-folder",))
    finally:
        os.rmdir(dg)
    r_rel_wt = os.path.join(P, "client", "sec-wt")
    git("-C", r_client_secret, "worktree", "add", "-q", r_rel_wt, "-b", "wt-rel")
    wfile(os.path.join(r_rel_wt, ".git"), "gitdir: ../secret/.git/worktrees/sec-wt\n")
    wfile(os.path.join(r_client_secret, ".git", "worktrees", "sec-wt", "commondir"), os.path.join(r_client_secret, ".git") + "\n")
    expect("apfs-rel-wt", os.path.join(P, "CLIENT", "sec-wt"), "client/secret", ("client/secret",), ("client/secret", "secret"))
    wt_up = os.path.join(".CLAUDE", "WORKTREES")
    expect("apfs-wt-demo", os.path.join(r_demo_real, wt_up, "t", "nested"), "nested", (), ("org/demo", "demo", "nested"))
    expect("apfs-wt-notes-out", os.path.join(r_notes_out, wt_up, "t", "nested"), "nested", (), ("notes", "nested"))
    expect("apfs-wt-open-sec", os.path.join(r_open, wt_up, "secret"), "open", ("open",), ("open",), ("secret",))
    expect("apfs-wt-open-sec-child", os.path.join(r_open, wt_up, "secret", "sub", "f.py"), "open", ("open",), ("open",), ("secret",))
    expect("apfs-wt-client-linked", os.path.join(P, "client", "linked-repo", wt_up, "t", "nested"), "nested", (), ("client/linked-repo", "linked-repo", "nested"))

# Unreadable worktree .git / commondir / gitdir files fail closed (unknown=True)
if os.geteuid() != 0:
    wt_admin = os.path.join(r_client_secret, ".git", "worktrees", "secret-wt")
    for gf in (os.path.join(r_secret_wt, ".git"), os.path.join(wt_admin, "commondir"), os.path.join(wt_admin, "gitdir")):
        os.chmod(gf, 0)
        try:
            got = jev.named(r_secret_wt, reg=REG)
            check(got.unknown and got.keys == (), "mode-0000 %s must fail closed: %r" % (gf, got))
        finally:
            os.chmod(gf, 0o644)

# Symlinked higher ancestor of worktree back-pointer cannot forge a registered checkout
wt_holder = os.path.join(T, "wt-holder")
os.makedirs(wt_holder)
r_wt_sub = os.path.join(wt_holder, "open-wt-sub")
git("-C", r_open, "worktree", "add", "-q", r_wt_sub, "-b", "wt-holder-sub")
r_forged_holder = os.path.join(P, "forged-holder")
r_forged_sub = os.path.join(r_forged_holder, "open-wt-sub")
os.makedirs(r_forged_sub)
wfile(os.path.join(r_forged_sub, ".git"), "gitdir: %s\n" % os.path.join(r_open, ".git", "worktrees", "open-wt-sub"))
shutil.rmtree(wt_holder)
os.symlink(r_forged_holder, wt_holder)
n_fh = expect("forged-holder", r_forged_sub, "forged-holder/open-wt-sub", (), ("forged-holder/open-wt-sub",))
check(n_fh.checkout == r_forged_sub, "forged-holder checkout must be itself: %r" % (n_fh,))

# Popping a symlink inside a confidential checkout preserves confidential prefix
to_open_dir = os.path.join(r_client_secret, "to-open-dir")
os.symlink(os.path.join(r_open, "sub"), to_open_dir)
expect("pop-conf-slink", os.path.join(to_open_dir, "..", "state.json"), "open", ("open",),
       ("client/secret", "secret", "open"))

# Enclosing .git outside PROJECTS, above main, and linked-worktree owners + multi-level agent worktrees
r_abs_nested = mkrepo(os.path.join(r_abs, "nested"))
git("-C", r_abs, "submodule", "-q", "add", r_sub_src, "vendor/sub")
r_abs_sub = os.path.join(r_abs, "vendor", "sub")
expect("abs-nested", r_abs_nested, "nested", (), (r_abs, "abs-repo", "nested"))
expect("abs-sub", r_abs_sub, "sub", (), (r_abs, "abs-repo", "sub"))
expect("phys-demo-nested", r_demo_nested, "nested", (), ("org/demo", "demo", "nested"))
r_notes_nested = mkrepo(os.path.join(r_notes_real, "nested"))
expect("phys-notes-nested", r_notes_nested, "nested", (), ("mynotes", "notes", "nested"))
r_exact_nested_wt = os.path.join(T, "exact-nested-wt")
git("-C", r_exact_nested, "worktree", "add", "-q", r_exact_nested_wt, "-b", "wt-en")
expect("ext-wt-exact-nested", r_exact_nested_wt, "exact/priv/nested", (), ("exact/priv", "priv", "exact/priv/nested"))
r_exact_wt_nested_ext = os.path.join(T, "exact-wt-nested-ext")
git("-C", r_exact_wt_nested, "worktree", "add", "-q", r_exact_wt_nested_ext, "-b", "wt-ewn")
expect("ext-wt-exact-wt-nested", r_exact_wt_nested_ext, "exact/priv/%s/t/nested" % WT, (), ("exact/priv", "priv"))
r_notes_out_nested_ext = os.path.join(T, "notes-out-nested-ext")
git("-C", r_notes_out_nested, "worktree", "add", "-q", r_notes_out_nested_ext, "-b", "wt-non")
expect("ext-wt-notes-out-nested", r_notes_out_nested_ext, "nested", (), ("notes", "nested"))
r_secret_wt_wt = os.path.join(r_secret_wt, WT, "t")
git("-C", r_secret_wt, "worktree", "add", "-q", r_secret_wt_wt, "-b", "wt-sw-t")
r_secret_wt_nested = mkrepo(os.path.join(r_secret_wt_wt, "nested"))
expect("wt-of-wt-nested", r_secret_wt_nested, "nested", (), ("client/secret", "secret", "nested"))
r_open_wt_multi = os.path.join(r_open, WT, "team", "secret")
git("-C", r_open, "worktree", "add", "-q", r_open_wt_multi, "-b", "wt-team-sec")
f_open_wt_multi = wfile(os.path.join(r_open_wt_multi, "sub", "f.py"))
expect("wt-multi-child", f_open_wt_multi, "open", ("open",), ("open",), ("secret",))

# Peer paths: abs key under projects, dotdot abs key, case-insensitive worktree names, parent keys
reg_peer = {"repos": dict(REG["repos"], **{
    "/qxci/projects/abs-peer": {}, "/qxci/elsewhere/x/../foo": {}, "/qxci/abs-dir": {},
})}
expect("peer-abs-in-proj", "/qxci/projects/abs-peer", "abs-peer", ("/qxci/projects/abs-peer",), ("/qxci/projects/abs-peer", "abs-peer"), reg=reg_peer)
expect("peer-dotdot-key", "/qxci/elsewhere/foo", "foo", (), ("/qxci/elsewhere/foo", "foo"), reg=reg_peer)
wt_up_str = os.path.join(".CLAUDE", "WORKTREES")
expect("peer-wt-ci-owner", "/qxci/projects/exact/priv/%s/t/nested" % wt_up_str,
       "exact/priv/%s/t/nested" % wt_up_str, (), ("exact/priv", "priv", "nested"), reg=reg_peer)
expect("peer-wt-ci-open", "/qxci/projects/open/%s/secret" % wt_up_str,
       "open/%s/secret" % wt_up_str, (), ("open",), ("secret",), reg=reg_peer)
expect("peer-sub-exact", "/qxci/projects/exact/priv/sub", "exact/priv/sub", (), ("exact/priv", "priv", "exact/priv/sub"), reg=reg_peer)
expect("peer-sub-client", "/qxci/projects/client/secret/sub/doc.md", "client/secret/sub/doc.md", (), ("client/secret", "secret"), reg=reg_peer)
expect("peer-sub-abs", "/qxci/abs-dir/sub/doc.md", "doc.md", (), ("/qxci/abs-dir", "abs-dir"), reg=reg_peer)

# Dangling symlink into registered checkout & nonexistent / ENOTDIR local paths
dang_open = os.path.join(P, "dang-open")
os.symlink(os.path.join(r_open, "missing"), dang_open)
n_do = expect("dang-open", dang_open, "dang-open", (), ("dang-open", "open"))
check(n_do.checkout is None and not n_do.under_projects, "dang-open must be unregistered non-checkout: %r" % (n_do,))
check(jev.named(dang_open, reg=REG, from_cwd=True).unknown, "dang-open from_cwd must be unknown")
r_secret_top = mkrepo(os.path.join(P, "secret-top"))
shortcut_sec = os.path.join(T, "shortcut-sec")
os.symlink(r_client_secret, shortcut_sec)
slink_sec = os.path.join(T, "slink-sec")
os.symlink(os.path.join(r_client_secret, "sub"), slink_sec)
for tag, mp, want in (
    ("miss-exact", os.path.join(r_exact, "missing.json"), ("exact/priv", "priv")),
    ("miss-top", os.path.join(r_secret_top, "missing.json"), ("secret-top",)),
    ("miss-demo", os.path.join(P, "org", "demo", "missing.json"), ("org/demo", "demo")),
    ("miss-abs", os.path.join(r_abs, "missing.json"), (r_abs, "abs-repo")),
    ("miss-short-sec", os.path.join(shortcut_sec, "missing.json"), ("client/secret", "secret")),
    ("miss-slink-sec", os.path.join(slink_sec, "..", "missing.json"), ("client/secret", "secret")),
    ("miss-mynotes", os.path.join(P, "mynotes", "gone.md"), ("mynotes", "notes")),
    ("miss-sec-gone", os.path.join(r_client_secret, "gone.json"), ("client/secret", "secret")),
    ("miss-enotdir", os.path.join(r_client_secret, "state.json", "extra"), ("client/secret", "secret")),
    ("miss-vault-notes", os.path.join(r_notes_real, "gone.md"), ("mynotes", "notes")),
):
    got = jev.named(mp, reg=REG)
    check(not got.unknown and got.keys == () and got.checkout is None and not got.under_projects,
          "%s unregistered non-checkout: %r" % (tag, got))
    for w in want:
        check(w in got.names, "%s missing %r in %r" % (tag, w, got.names))

# Interior children of symlinked checkouts and internal symlinks must not leak subdir/file basenames
os.makedirs(os.path.join(r_linked_real, "sub"), exist_ok=True)
wfile(os.path.join(r_linked_real, "secret", "f.py"))
wfile(os.path.join(r_linked_real, "notes", "doc.md"))
wfile(os.path.join(r_open, "secret", "f.py"))
os.symlink(os.path.join(r_open, "secret"), os.path.join(r_open, "dir-link"))
expect("linked-sub-noleak", os.path.join(P, "linked", "sub"), "linked", ("linked",), ("linked",), ("sub",))
expect("linked-sec-noleak", os.path.join(P, "linked", "secret", "f.py"), "linked", ("linked",), ("linked",), ("secret", "f.py"))
expect("linked-notes-noleak", os.path.join(P, "linked", "notes", "doc.md"), "linked", ("linked",), ("linked",), ("notes", "doc.md"))
expect("open-dirlink-noleak", os.path.join(r_open, "dir-link", "f.py"), "open", ("open",), ("open",), ("dir-link", "secret", "f.py"))

# Multi-level non-git confidential folders (under PROJECTS and absolute)
plain_sub = os.path.join(P, "client", "plain-conf", "sub")
os.makedirs(plain_sub, exist_ok=True)
f_plain_sub = wfile(os.path.join(plain_sub, "notes.json"))
f_plain_sub_f = wfile(os.path.join(plain_sub, "f.json"))
link_plain_sub_open = os.path.join(plain_sub, "to-open.json")
os.symlink(os.path.join(r_open, "state.json"), link_plain_sub_open)
link_plain_open_dir = os.path.join(P, "client", "plain-conf", "to-open-dir")
os.symlink(r_open, link_plain_open_dir)
r_plain_subrepo = mkrepo(os.path.join(P, "client", "plain-conf", "subrepo"))
link_open_plain_sub = os.path.join(r_open, "to-plain-sub.json")
os.symlink(f_plain_sub_f, link_open_plain_sub)
for tag, pp in (
    ("plain-a", plain_sub), ("plain-b", f_plain_sub), ("plain-c", link_plain_sub_open), ("plain-f", link_open_plain_sub),
):
    got = jev.named(pp, reg=REG)
    check("client/plain-conf" in got.names and "plain-conf" in got.names, "%s missing plain-conf: %r" % (tag, got.names))
for tag, pp in (("plain-d", link_plain_open_dir), ("plain-e", r_plain_subrepo)):
    got = jev.named(pp, reg=REG)
    check("client/plain-conf" in got.names, "%s missing client/plain-conf: %r" % (tag, got.names))
r_plain_sub_nested = mkrepo(os.path.join(r_plain_subrepo, "nested"))
check("client/plain-conf" in jev.named(r_plain_sub_nested, reg=REG).names,
      "nested repo under plain-conf subrepo must keep client/plain-conf")
r_org_team_app = mkrepo(os.path.join(P, "org", "team", "app"))
expect("three-level-no-team", r_org_team_app, "org/team/app", (), ("org/team/app", "app"), ("team", "org"))
top_plain_sub = os.path.join(P, "plain-conf", "sub")
f_top_plain = wfile(os.path.join(top_plain_sub, "notes.json"))
for tag, pp in (("plain-top-dir", top_plain_sub), ("plain-top-file", f_top_plain)):
    got = jev.named(pp, reg=REG)
    check("plain-conf" in got.names, "%s missing plain-conf: %r" % (tag, got.names))
dg_p = os.path.join(P, ".git")
os.mkdir(dg_p)
try:
    for tag, pp, need in (
        ("pgit-plain-b", f_plain_sub, ("client/plain-conf", "plain-conf")),
        ("pgit-plain-c", link_plain_sub_open, ("client/plain-conf", "plain-conf")),
        ("pgit-plain-e", r_plain_subrepo, ("client/plain-conf",)),
        ("pgit-plain-top", f_top_plain, ("plain-conf",)),
    ):
        got = jev.named(pp, reg=REG)
        for w in need:
            check(w in got.names, "%s missing %r with PROJECTS/.git: %r" % (tag, w, got.names))
finally:
    os.rmdir(dg_p)

# Standalone clone in agent worktrees dir, enclosing alias/target, unreadable enclosing worktree
r_open_wt_standalone = mkrepo(os.path.join(r_open, WT, "standalone-sec"))
r_open_wt_standalone_n = mkrepo(os.path.join(r_open_wt_standalone, "nested"))
check("standalone-sec" in jev.named(r_open_wt_standalone_n, reg=REG).names,
      "standalone clone inside agent worktrees dir must keep its basename for nested repo")
r_unlisted_notes = mkrepo(os.path.join(T, "vault", "unlisted-notes"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_unlisted_notes, "to-open.json"))
os.symlink(r_unlisted_notes, os.path.join(P, "open-alias"))
expect("alias-unlisted-target", os.path.join(P, "open-alias", "to-open.json"), "open", ("open",),
       ("open-alias", r_unlisted_notes, "unlisted-notes", "open"))
r_foo_wt_plain = os.path.join(r_foo_real, "wt")
git("-C", r_foo_real, "worktree", "add", "-q", r_foo_wt_plain, "-b", "wt-plain-f")
mkrepo(os.path.join(r_foo_wt_plain, "nested"))
expect("linked-wt-alias", os.path.join(P, "client", "linked-repo", "wt", "nested"), "nested", (),
       ("client/linked-repo", "linked-repo", "nested"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_client_site, "to-open.json"))
os.symlink(r_client_site, os.path.join(r_open, "to-site"))
expect("sym-to-site-open", os.path.join(r_open, "to-site", "to-open.json"), "open", ("open",),
       ("client/site", "site", "open"))
os.symlink(os.path.join(r_open, "sub"), os.path.join(r_client_site, "sub-link"))
os.symlink(r_client_site, os.path.join(T, "shortcut-site"))
expect("shortcut-site-pop", os.path.join(T, "shortcut-site", "sub-link", "..", "state.json"), "open", ("open",),
       ("client/site", "site", "open"))
if os.geteuid() != 0:
    r_sw_nested = mkrepo(os.path.join(r_secret_wt, "nested"))
    sw_git = os.path.join(r_secret_wt, ".git")
    os.chmod(sw_git, 0)
    try:
        got = jev.named(r_sw_nested, reg=REG)
        check(got.unknown and got.keys == (), "unreadable enclosing worktree .git must fail closed: %r" % (got,))
    finally:
        os.chmod(sw_git, 0o644)

# Outside-PROJECTS symlinks to open repo + symlink into PROJECTS from outside checkout
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_demo_real, "to-open.json"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_notes_real, "to-open.json"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_secret_wt, "to-open.json"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_demo_wt, "to-open.json"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_abs, "to-open.json"))
os.symlink(P, os.path.join(r_notes_real, "to-proj"))
try:
    os.chdir(os.path.join(P, "org", "demo"))
    expect("out-demo-slink", "./to-open.json", "open", ("open",), ("org/demo", "demo", "open"))
    os.chdir(os.path.join(P, "mynotes"))
    expect("out-notes-slink", "./to-open.json", "open", ("open",), ("mynotes", "notes", "open"))
    os.chdir(r_secret_wt)
    expect("out-secwt-slink", "./to-open.json", "open", ("open",), ("client/secret", "secret", "open"))
finally:
    os.chdir(cwd0)
expect("out-demo-wt-slink", os.path.join(r_demo_wt, "to-open.json"), "open", ("open",), ("org/demo", "demo", "open"))
expect("out-abs-slink", os.path.join(r_abs, "to-open.json"), "open", ("open",), (r_abs, "abs-repo", "open"))
expect("out-notes-to-proj", os.path.join(r_notes_real, "to-proj", "open"), "open", ("open",), ("mynotes", "notes", "open"))

# Mixed-case nested peer worktree, intermediate dangling symlinks, absent registered peer keys
for mixed_peer in (
    "/qxci/projects/open/%s/evil-nested/%s/x" % (wt_up_str, WT),
    "/qxci/projects/open/%s/t/%s/t2" % (wt_up_str, WT),
):
    check(jev.named(mixed_peer, reg=REG).keys == (), "mixed-case nested peer wt must stay unregistered: %s" % mixed_peer)
os.symlink(os.path.join(r_client_secret, "gone_dir"), os.path.join(r_open, "dang-to-sec"))
os.symlink(os.path.join(r_notes_real, "gone_dir"), os.path.join(r_open, "dang-to-notes"))
os.symlink(os.path.join(r_client_secret, "gone_dir"), os.path.join(T, "dang-out"))
os.symlink("/nonexistent/somewhere", os.path.join(T, "dang-fake"))
for tag, dp, want in (
    ("inter-dang-sec", os.path.join(r_open, "dang-to-sec", "file.json"), ("client/secret", "secret")),
    ("inter-dang-sec-dd", os.path.join(r_open, "dang-to-sec", ".."), ("client/secret", "secret")),
    ("inter-dang-notes", os.path.join(r_open, "dang-to-notes", "file.json"), ("mynotes", "notes")),
    ("inter-dang-out", os.path.join(T, "dang-out", "file.json"), ("client/secret", "secret")),
):
    got = jev.named(dp, reg=REG)
    check(not got.unknown and got.keys == (), "%s must be unregistered: %r" % (tag, got))
    for w in want:
        check(w in got.names, "%s missing %r in %r" % (tag, w, got.names))
check(jev.named(os.path.join(T, "dang-fake", "projects", "open"), reg=REG).keys == (),
      "dangling symlink prefix must not register peer key")
reg_uncloned = {"repos": dict(REG["repos"], **{"uncloned-reg": {}, "org/app2": {}})}
expect("absent-uncloned-reg", os.path.join(P, "uncloned-reg"), "uncloned-reg", ("uncloned-reg",), ("uncloned-reg",), reg=reg_uncloned)
expect("absent-org-app2", os.path.join(P, "org", "app2"), "org/app2", ("org/app2",), ("org/app2", "app2"), ("org",), reg=reg_uncloned)
expect("absent-other-host-wt", os.path.join(P, "open", WT, "other-host-wt"), "open", ("open",), ("open",), reg=reg_uncloned)
check("org/uncloned-conf/f.json" in jev.named(os.path.join(proj_link, "org", "uncloned-conf", "f.json"), reg=REG).names,
      "proj-link nonexistent path must keep PROJECTS-relative name")
check("client/missing-repo/f.json" in jev.named(os.path.join(proj_link, "client", "missing-repo", "f.json"), reg=REG).names,
      "proj-link nonexistent client path must keep PROJECTS-relative name")
if os.path.exists(os.path.join(H, "PROJECTS")):
    check("client/missing-repo/f.json" in jev.named(os.path.join(H, "PROJECTS", "client", "missing-repo", "f.json"), reg=REG).names,
          "APFS PROJECTS nonexistent path must keep PROJECTS-relative name")
    r_boring = mkrepo(os.path.join(T, "elsewhere", "boring"))
    os.symlink(r_boring, os.path.join(P, "org", "secret-alias"))
    reg_apfs = {"repos": dict(REG["repos"], **{"org/secret-alias": {}})}
    check("org/demo" in jev.named(os.path.join(T, "ELSEWHERE", "DEMO"), reg=reg_apfs).names, "APFS ELSEWHERE/DEMO needs org/demo")
    check("org/demo" in jev.named(os.path.join(T, "ELSEWHERE", "demo"), reg=reg_apfs).names, "APFS ELSEWHERE/demo needs org/demo")
    check("mynotes" in jev.named(os.path.join(T, "VAULT", "notes"), reg=reg_apfs).names, "APFS VAULT/notes needs mynotes")
    check("mynotes" in jev.named(os.path.join(T, "VAULT", "NOTES"), reg=reg_apfs).names, "APFS VAULT/NOTES needs mynotes")
    check("mynotes" in jev.named(os.path.join(T, "VAULT", "notes", "nested"), reg=reg_apfs).names, "APFS VAULT/notes/nested needs mynotes")
    got_b = jev.named(os.path.join(T, "ELSEWHERE", "BORING"), reg=reg_apfs)
    check("org/secret-alias" in got_b.names and "secret-alias" in got_b.names, "APFS ELSEWHERE/BORING needs secret-alias: %r" % (got_b.names,))
abs_plain = os.path.join(T, "abs-plain")
abs_plain_sub = os.path.join(abs_plain, "sub")
f_abs_plain = wfile(os.path.join(abs_plain_sub, "f.json"))
reg_ap = {"repos": dict(REG["repos"], **{abs_plain: {}})}
for tag, pp in (("abs-plain-dir", abs_plain_sub), ("abs-plain-file", f_abs_plain)):
    got = jev.named(pp, reg=reg_ap)
    check(abs_plain in got.names and "abs-plain" in got.names, "%s missing abs-plain: %r" % (tag, got.names))

check(jev.named("/qxci/projects/unlisted/../open", reg=REG).keys == (), "peer path with .. must not register")
check(jev.named("/qxci/projects/OPEN", reg={"repos": {"open": {}}}).keys == (), "peer case mismatch must read unregistered")
check(jev.named(r_open, reg={"repos": {"Open": {}}}).keys == (), "case mismatch on disk must read unregistered")
check(jev.named(r_open, reg={}).keys == () and jev.named(r_open, reg={}).label == "open", "empty registry keeps label")
check(jev.named(os.path.join(r_abs, "sub"), reg={"repos": {r_abs_link: {}}}).keys == (r_abs_link,), "abs symlink key keeps key")
check(jev.named(r_open, reg={"repos": {"..": {}, "open/..": {}}}).keys == (), "dotdot registry keys never match")
# ---- the landing review's cases ------------------------------------------------------------------------
has, lacks = (lambda src, *want, reg=REG: check(set(want) <= set(jev.named(src, reg=reg).names), "%s lacks one of %r: %r" % (src, want, jev.named(src, reg=reg)))), \
    (lambda src, *bad, reg=REG: check(not set(bad) & set(jev.named(src, reg=reg).names), "%s has one of %r: %r" % (src, bad, jev.named(src, reg=reg))))
# a missing path spelled with .. carries what it reaches, never what it passes by
dotted = os.path.join(P, "client", "secret", "..", "..", "open", "missing.json")
has(dotted, "open", "open/missing.json")
lacks(dotted, "client/secret", "secret", "client/secret/../../open/missing.json")
lacks(os.path.join(P, "..", "elsewhere", "missing.json"), "../elsewhere/missing.json")
# a registered plain folder linked into PROJECTS keeps its key by its real path, itself and below
plain_real = os.path.join(T, "elsewhere", "plain-real")
f_plain_real = wfile(os.path.join(plain_real, "f.json"))
os.symlink(plain_real, os.path.join(P, "plainlink"))
reg_pl = {"repos": dict(REG["repos"], plainlink={})}
for pp in (plain_real, f_plain_real, os.path.join(P, "plainlink", "f.json")): has(pp, "plainlink", reg=reg_pl)
# a worktree of a repo whose git dir lives elsewhere is its repo's, registered; with no key it is the store's
r_sep_wt, r_sep_in = os.path.join(T, "sep-wt"), os.path.join(r_sep, WT, "t")
git("-C", r_sep, "commit", "-q", "--allow-empty", "-m", "init")
git("-C", r_sep, "worktree", "add", "-q", r_sep_wt, "-b", "wt-sep")
git("-C", r_sep, "worktree", "add", "-q", r_sep_in, "-b", "wt-sep-in")
r_stored, store = os.path.join(P, "client", "stored"), os.path.join(T, "gits", "stored.git")
mkrepo(r_stored)
os.makedirs(os.path.dirname(store))
os.rename(os.path.join(r_stored, ".git"), store)
os.symlink(store, os.path.join(r_stored, ".git"))
r_stored_wt = os.path.join(T, "stored-wt")
git("-C", r_stored, "worktree", "add", "-q", r_stored_wt, "-b", "wt-stored")
reg_st = {"repos": dict(REG["repos"], **{"client/stored": {}})}
expect("sep-wt", r_sep_wt, "sep", ("sep",), ("sep", "sep-wt"))
expect("sep-in", r_sep_in, "sep", ("sep",), ("sep",))
expect("stored-wt", r_stored_wt, "client/stored", ("client/stored",), ("client/stored", "stored"), reg=reg_st)
check(jev.named(r_sep_wt, reg={}).keys == () and not jev.named(r_sep_wt, reg={}).unknown, "an unlisted store's worktree stays unregistered")
# the store may itself be named .git, and every key whose .git names one store is named
r_stored4 = os.path.join(P, "client", "stored4")
os.makedirs(os.path.join(T, "stores", "s4"))
git("init", "-q", "--separate-git-dir", os.path.join(T, "stores", "s4", ".git"), r_stored4)
git("-C", r_stored4, "commit", "-q", "--allow-empty", "-m", "init")
r_s4_wt = os.path.join(T, "s4-wt")
git("-C", r_stored4, "worktree", "add", "-q", r_s4_wt, "-b", "wt-s4")
r_twin = os.path.join(P, "client", "twin2")
os.makedirs(r_twin)
shutil.copy(os.path.join(r_sep, ".git"), os.path.join(r_twin, ".git"))
reg_s4 = {"repos": dict(REG["repos"], **{"client/stored4": {}, "client/twin2": {}, "gitlink": {}, "lnstore": {}})}
expect("stored4-wt", r_s4_wt, "client/stored4", ("client/stored4",), ("client/stored4", "stored4"), reg=reg_s4)
has(r_sep_wt, "sep", "client/twin2", reg=reg_s4)
# a link to a registered checkout's .git never takes that checkout's worktrees, its key listed or not
check(jev.named(r_open_wt_out, reg=reg_s4).keys == ("open",), "gitlink must not own open's worktree")
check(jev.named(r_open_wt_out, reg={"repos": {"gitlink": {}}}).keys == (), "gitlink must not register an unlisted repo's worktree")
r_open_far = mkrepo(os.path.join(T, "vault2", "notes2"))
wfile(os.path.join(r_open_far, "README"))
os.makedirs(os.path.join(P, "gl2"))
os.symlink(os.path.join(r_open_far, ".git"), os.path.join(P, "gl2", ".git"))
r_far_wt = os.path.join(T, "foo-wt")
git("-C", r_open_far, "worktree", "add", "-q", r_far_wt, "-b", "wt-far")
expect("far-wt", r_far_wt, "notes2", (), ("notes2", "foo-wt"), reg={"repos": {"gl2": {}}})
os.unlink(os.path.join(r_open_far, "README"))
has(r_far_wt, "notes2", reg={"repos": {"gl2": {}}})  # an empty checkout looks like a mere store: its name stays
# a store kept under PROJECTS is its folder's own, and the checkout that names it is named too
r_s5, r_s5_wt = os.path.join(P, "client", "s5"), os.path.join(T, "s5-wt")
os.makedirs(os.path.join(P, "stores", "s5"))
git("init", "-q", "--separate-git-dir", os.path.join(P, "stores", "s5", ".git"), r_s5)
git("-C", r_s5, "commit", "-q", "--allow-empty", "-m", "init")
git("-C", r_s5, "worktree", "add", "-q", r_s5_wt, "-b", "wt-s5")
has(r_s5_wt, "client/s5", reg={"repos": {"client/s5": {}}})
# a repo nested in a checkout of a shared store carries every key of that store
for pp in (mkrepo(os.path.join(r_sep_wt, "nested")), mkrepo(os.path.join(r_sep, "nested"))): has(pp, "sep", "client/twin2", reg=reg_s4)
# a key that is a link is not read past while a store's owner is looked for
os.makedirs(os.path.join(T, "far", "lnstore"))
os.symlink(os.path.join(T, "far", "lnstore"), os.path.join(P, "lnstore"))
read, real_line = [], jev._git_line
jev._git_line = lambda p: (read.append(p), real_line(p))[1]
try: jev.named(r_s4_wt, reg=reg_s4)
finally: jev._git_line = real_line
check(read and not any("lnstore" in p for p in read), "a linked key's folder was read: %r" % (read,))
# another host's spelling in other letters names the key at the root too, and registers nothing
expect("peer-case", "/qxci/projects/Client/Secret", "Client/Secret", (), ("client/secret", "secret"))
# a missing file past a link back to PROJECTS, and below a link to a group folder
has(os.path.join(T, "vault", "notes", "to-proj", "nosuch.json"), "mynotes", "notes")
has(os.path.join(T, "vault", "notes", "to-proj", ".", "nosuch.json"), "mynotes", "notes")
has(os.path.join(T, "vault", "notes", "to-proj", "open", "..", "nosuch.json"), "mynotes", "notes")
os.symlink(os.path.join(P, "client"), os.path.join(T, "cl"))
has(os.path.join(T, "cl", "missing-repo", "f.json"), "client", "client/missing-repo/f.json")
has(os.path.join(T, "cl", "unc", "f.json"), "client/unc", reg={"repos": {"client/unc": {}}})
# a missing file keeps the absolute key above the folder a link reaches
os.symlink(abs_plain_sub, os.path.join(T, "ap-link"))
has(os.path.join(T, "ap-link", "gone.json"), abs_plain, "abs-plain", reg=reg_ap)
# a folder that only shares a key's name does not lend it to a missing file
os.makedirs(os.path.join(T, "docs", "open"))
lacks(os.path.join(T, "docs", "open", "gone.json"), "open")
# a missing path that left a repo by a link and .. still carries the repo
os.symlink(r_open, os.path.join(r_client_secret, "to-open-root"))
has(os.path.join(r_client_secret, "to-open-root", "..", "gone.json"), "client/secret", "secret")
# a key linked to a plain folder inside PROJECTS, a checkout's subfolder too, is named by the real path
f_plain_x, f_privdir = wfile(os.path.join(P, "client", "plain-x", "f.json")), wfile(os.path.join(r_open, "privdir", "f.json"))
os.symlink(os.path.dirname(f_plain_x), os.path.join(P, "vaultish"))
os.symlink(os.path.dirname(f_privdir), os.path.join(P, "privkey"))
reg_in = {"repos": dict(REG["repos"], vaultish={}, privkey={}, vaultout={})}
for pp in (f_plain_x, os.path.dirname(f_plain_x), os.path.join(P, "client", "plain-x", "gone.json")): has(pp, "vaultish", reg=reg_in)
for pp in (f_privdir, os.path.dirname(f_privdir)): has(pp, "privkey", "open", reg=reg_in)
# a worktree inside a registered plain folder carries that folder's key
os.makedirs(os.path.join(T, "out-x"))
os.symlink(os.path.join(T, "out-x"), os.path.join(P, "vaultout"))
git("-C", r_open, "worktree", "add", "-q", os.path.join(T, "out-x", "wt"), "-b", "wt-outx")
has(os.path.join(T, "out-x", "wt"), "vaultout", "open", reg=reg_in)
# a file below a checkout's root carries its own path under PROJECTS, not its folder's bare name
f_docs = wfile(os.path.join(r_open, "docs", "private", "n.md"))
has(f_docs, "open/docs/private/n.md", "open")
lacks(f_docs, "private", "n.md")
# a folder below which the missing part is undone by .. is named as itself
has(os.path.join(r_secret_wt, "nosuch", ".."), "client/secret", "secret")
has(os.path.join(P, "mynotes", "nosuch", ".."), "mynotes", "notes")
# a missing file below a link out of a worktree, or under a group folder a guarded repo links to
f_plainout = wfile(os.path.join(T, "plainout", "x.json"))
os.symlink(os.path.dirname(f_plainout), os.path.join(r_secret_wt, "to-plain"))
for leaf in ("x.json", "gone.json"): has(os.path.join(r_secret_wt, "to-plain", leaf), "client/secret", "secret")
has(os.path.join(T, "vault", "notes", "to-proj", "client", "gone.json"), "mynotes", "notes")
# a link the path only passes and leaves by .. lends its holder's names, not its target's
os.symlink(r_client_secret, os.path.join(r_open, "to-sec"))
for leaf in ("state.json", "gone.json"): lacks(os.path.join(r_open, "to-sec", "..", "site", leaf), "client/secret", "secret")
# a registered subfolder is named where the path leaves it by a link inside the same checkout
os.symlink(os.path.join(r_open, "docs"), os.path.join(r_open, "privdir", "to-docs"))
for leaf in ("private/n.md", "gone.md"): has(os.path.join(r_open, "privdir", "to-docs", leaf), "privkey", "open", reg=reg_in)
# a registered plain folder that holds a repo is named through that repo's outside worktree
r_px = mkrepo(os.path.join(P, "client", "px", "r"))
os.symlink(os.path.dirname(r_px), os.path.join(P, "vish"))
r9_wt = os.path.join(T, "r9-wt")
git("-C", r_px, "worktree", "add", "-q", r9_wt, "-b", "wt-r9")
os.symlink(f_docs, os.path.join(r9_wt, "lnk.md"))
for pp in (r9_wt, mkrepo(os.path.join(r9_wt, "nested")), os.path.join(r9_wt, "lnk.md")): has(pp, "vish", reg={"repos": dict(REG["repos"], vish={})})
# a relative Path is a path, never a key
os.chdir(r_client_secret)
try:
    check(jev.named(Path("./state.json"), reg=REG).keys == ("client/secret",), "a relative Path must be read as a path")
    got = jev.named(Path("open"), reg=REG)
    check(got.keys == () and "client/secret" in got.names, "a relative Path named like a key must not be the key")
finally:
    os.chdir(cwd0)
# a key linked to a worktree is named at the worktree's root as it is below it
os.symlink(r_open_wt_out, os.path.join(P, "priv-link"))
reg_pv = {"repos": dict(REG["repos"], **{"priv-link": {}})}
expect("priv-link", r_open_wt_out, "open", ("open",), ("priv-link", "open"), reg=reg_pv)
# a registry key that loops ends at the link cap
os.symlink("lb", os.path.join(P, "la"))
os.symlink("la", os.path.join(P, "lb"))
check(jev.named(r_open, reg={"repos": {"la": {}, "la/x": {}, "open": {}}}).keys == ("open",), "a looping key never matches")
# PROJECTS under a parent of the same name: an absent path is keyed from the real projects folder
nested_proj = os.path.join(T, "projects", "u", "projects")
os.makedirs(nested_proj)
jev.common.PROJECTS = Path(nested_proj)
try:
    expect("nested-projects", os.path.join(nested_proj, "gone"), "gone", ("gone",), ("gone",), reg={"repos": {"gone": {}}})
finally:
    jev.common.PROJECTS = Path(P)
jev.common.PROJECTS = Path(proj_link)
try:
    check(jev.named(proj_link, reg=REG).unknown, "symlinked PROJECTS root must be unknown")
    check(jev.named(P, reg=REG).unknown, "real PROJECTS root under symlinked PROJECTS must be unknown")
    expect("27b", os.path.join(proj_link, "open"), "open", ("open",), ("open",))
    expect("27c", r_open, "open", ("open",), ("open",))
finally:
    jev.common.PROJECTS = Path(P)
code_dir = os.path.join(T, "code")
os.makedirs(code_dir)
my_proj = os.path.join(T, "my-projects")
os.symlink(code_dir, my_proj)
jev.common.PROJECTS = Path(my_proj)
try:
    check("client/missing-repo/f.json" in jev.named(os.path.join(code_dir, "client", "missing-repo", "f.json"), reg=REG).names,
          "my-projects->code nonexistent path must keep PROJECTS-relative name")
finally:
    jev.common.PROJECTS = Path(P)
reg_file = wfile(os.path.join(T, "repos.json"), '{"repos": {"open": {}}}\n')
os.environ["CLAUDE_REPOS_JSON"] = reg_file
check(jev.named(r_open).keys == ("open",), "reg=None reads CLAUDE_REPOS_JSON")
wfile(reg_file, "{torn")
check(jev.named(r_open).keys == () and jev.named(r_open).label == "open", "torn registry gives no keys")
os.unlink(reg_file)
check(jev.named(r_open).keys == () and jev.named(r_open).label == "open", "absent registry gives no keys")

# a worktree of a registered checkout whose .bare store is under PROJECTS or beside another file keeps its key
r_b1, r_b1_store, r_b1_wt = os.path.join(P, "client", "b1"), os.path.join(T, "gd1", ".bare"), os.path.join(T, "b1-wt")
os.makedirs(os.path.dirname(r_b1_store))
wfile(os.path.join(T, "gd1", "README"))
git("init", "-q", "--separate-git-dir", r_b1_store, r_b1)
git("-C", r_b1, "commit", "-q", "--allow-empty", "-m", "init")
git("-C", r_b1, "worktree", "add", "-q", r_b1_wt, "-b", "wt-b1")
r_b1_nested = mkrepo(os.path.join(r_b1_wt, "nested"))
r_b2, r_b2_store, r_b2_wt = os.path.join(P, "client", "b2"), os.path.join(P, "stores", "b2", ".bare"), os.path.join(T, "b2-wt")
os.makedirs(os.path.dirname(r_b2_store))
git("init", "-q", "--separate-git-dir", r_b2_store, r_b2)
git("-C", r_b2, "commit", "-q", "--allow-empty", "-m", "init")
git("-C", r_b2, "worktree", "add", "-q", r_b2_wt, "-b", "wt-b2")
reg_bare = {"repos": dict(REG["repos"], **{"client/b1": {}, "client/b2": {}})}
for pp in (r_b1_wt, r_b1_nested, os.path.join(r_b1_wt, "gone.md")):
    got = jev.named(pp, reg=reg_bare)
    check(not got.unknown and got.keys == () and {"client/b1", "b1"} <= set(got.names),
          "bare store beside file %s: %r" % (pp, got))
got_b2 = jev.named(r_b2_wt, reg=reg_bare)
check(not got_b2.unknown and got_b2.keys == () and {"client/b2", "b2"} <= set(got_b2.names),
      "bare store under PROJECTS %s: %r" % (r_b2_wt, got_b2))
# a link directly in PROJECTS popped by .. stops at the projects ceiling (keys at or above PROJECTS stay out)
wfile(os.path.join(r_client_site, "state.json"))
os.symlink(r_client_secret, os.path.join(P, "to-sec-top"))
os.symlink(P, os.path.join(P, "allp"))
reg_allp = {"repos": dict(REG["repos"], **{"allp": {}, H: {}, T: {}})}
lacks(os.path.join(P, "to-sec-top", "..", "site", "state.json"),
      "allp", "projects", P, H, os.path.basename(H), T, os.path.basename(T), reg=reg_allp)
# an empty outside main checkout whose store a registered folder links to keeps keys for folders above it
r_vlt_inner = mkrepo(os.path.join(T, "vlt", "inner"))
r_inner_wt = os.path.join(T, "inner-wt")
git("-C", r_vlt_inner, "worktree", "add", "-q", r_inner_wt, "-b", "wt-inner")
os.symlink(os.path.join(T, "vlt"), os.path.join(P, "vkey"))
os.makedirs(os.path.join(P, "gl9"))
os.symlink(os.path.join(r_vlt_inner, ".git"), os.path.join(P, "gl9", ".git"))
reg_gl9 = {"repos": dict(REG["repos"], vkey={}, gl9={})}
has(r_inner_wt, "gl9", "vkey", "vlt", "inner", r_vlt_inner, reg=reg_gl9)
# a missing part undone by .. that lands on PROJECTS through a link is unknown
for mp in (os.path.join(proj_link, "nosuch", ".."), os.path.join(r_notes_real, "to-proj", "nosuch", "..")):
    got = jev.named(mp, reg=REG)
    check(got.unknown and got.label is None and got.keys == (), "missing .. to linked PROJECTS %s: %r" % (mp, got))
# a missing path below a plain outside folder keeps an enclosing repo's bare name even when it equals the folder's
r_v8_diary = mkrepo(os.path.join(T, "v8", "diary"))
plain_diary = os.path.join(T, "plain", "diary")
plain_other = os.path.join(T, "plain", "other")
wfile(os.path.join(plain_diary, "x.json"))
os.makedirs(plain_other, exist_ok=True)
os.symlink(plain_diary, os.path.join(r_v8_diary, "to-x"))
os.symlink(plain_other, os.path.join(r_v8_diary, "to-y"))
for pp in (os.path.join(r_v8_diary, "to-x", "gone.json"), os.path.join(r_v8_diary, "to-x", "x.json"),
           os.path.join(r_v8_diary, "to-y", "gone.json")):
    has(pp, "diary", r_v8_diary)
# a key linked to an agent worktree keeps its own key without leaking the worktree's topic
os.symlink(r_open_wt_sec, os.path.join(P, "aw-link"))
reg_aw = {"repos": dict(REG["repos"], **{"aw-link": {}})}
has(f_open_wt_sec_child, "aw-link", "open", reg=reg_aw)
lacks(f_open_wt_sec_child, "secret", reg=reg_aw)
# an unreadable .git in a registered folder fails closed on its worktree without refusing other worktrees
r_hid, r_hid_store, r_hid_wt = os.path.join(P, "client", "hid"), os.path.join(T, "st", "a.git"), os.path.join(T, "hid-wt")
os.makedirs(os.path.dirname(r_hid_store))
git("init", "-q", "--separate-git-dir", r_hid_store, r_hid)
git("-C", r_hid, "commit", "-q", "--allow-empty", "-m", "init")
git("-C", r_hid, "worktree", "add", "-q", r_hid_wt, "-b", "wt-hid")
r_hid_nested = mkrepo(os.path.join(r_hid_wt, "nested"))
reg_hid = {"repos": dict(REG["repos"], **{"client/hid": {}})}
expect("hid-wt-ok", r_hid_wt, "client/hid", ("client/hid",), ("client/hid", "hid"), reg=reg_hid)
if os.geteuid() != 0:
    hid_git = os.path.join(r_hid, ".git")
    os.chmod(hid_git, 0)
    try:
        for pp in (r_hid_wt, r_hid_nested, os.path.join(r_hid_wt, "gone.md")):
            got = jev.named(pp, reg=reg_hid)
            check(got.unknown and got.keys == (), "unreadable owner .git %s must fail closed: %r" % (pp, got))
        expect("hid-other-wt-open", r_open_wt_out, "open", ("open",), ("open", "open-wt-out"), reg=reg_hid)
        expect("hid-other-wt-sep", r_sep_wt, "sep", ("sep",), ("sep", "sep-wt"), reg=reg_hid)
    finally:
        os.chmod(hid_git, 0o644)

# enclosing checkout recursion keeps ancestors and agent-worktree owners above a linked worktree's main checkout
r_sw_sub = mkrepo(os.path.join(r_secret_wt, "sub-nested"))
r_sw_sub_wt = os.path.join(T, "sw-nested-wt")
git("-C", r_sw_sub, "worktree", "add", "-q", r_sw_sub_wt, "-b", "wt-swn")
r_sw_sub_wt_deep = mkrepo(os.path.join(r_sw_sub_wt, "deep"))
link_sw_sub_open = os.path.join(r_sw_sub_wt, "to-open.json")
os.symlink(os.path.join(r_open, "state.json"), link_sw_sub_open)
has(r_sw_sub_wt_deep, "client/secret", "secret", "secret-wt")
expect("swn-to-open", link_sw_sub_open, "open", ("open",), ("client/secret", "secret", "secret-wt", "open"))
r_non_ext_deep = mkrepo(os.path.join(r_notes_out_nested_ext, "deep"))
link_non_ext_open = os.path.join(r_notes_out_nested_ext, "to-open.json")
os.symlink(os.path.join(r_open, "state.json"), link_non_ext_open)
has(r_non_ext_deep, "notes", r_notes_out)
expect("non-ext-to-open", link_non_ext_open, "open", ("open",), ("notes", r_notes_out, "open"))
if os.geteuid() != 0:
    sw_git2 = os.path.join(r_secret_wt, ".git")
    os.chmod(sw_git2, 0)
    try:
        for pp in (r_sw_sub_wt_deep, link_sw_sub_open):
            got = jev.named(pp, reg=REG)
            check(got.unknown and got.keys == (), "unreadable ancestor wt .git %s must fail closed: %r" % (pp, got))
    finally:
        os.chmod(sw_git2, 0o644)
# plain confidential ancestors survive entering PROJECTS through a symlink or symlinked PROJECTS
os.symlink(os.path.join(r_open, "state.json"), os.path.join(P, "plain-conf", "to-open.json"))
os.symlink(os.path.join(r_open, "sub"), os.path.join(P, "client", "plain-conf", "to-open-sub"))
for pp in (
    os.path.join(proj_link, "client", "plain-conf", "to-open.json"),
    os.path.join(proj_link, "client", "plain-conf", "sub", "to-open.json"),
    os.path.join(proj_link, "client", "plain-conf", "to-open-sub", "..", "state.json"),
    os.path.join(r_notes_real, "to-proj", "client", "plain-conf", "to-open.json"),
):
    has(pp, "client/plain-conf", "plain-conf")
has(os.path.join(proj_link, "client", "plain-conf", "to-open-dir"), "client/plain-conf")
has(os.path.join(proj_link, "plain-conf", "to-open.json"), "plain-conf")
sym_proj = os.path.join(H, "sym-projects")
os.symlink(P, sym_proj)
jev.common.PROJECTS = Path(sym_proj)
try:
    for pp in (
        os.path.join(sym_proj, "client", "plain-conf", "to-open.json"),
        os.path.join(sym_proj, "client", "plain-conf", "sub", "to-open.json"),
    ):
        has(pp, "client/plain-conf", "plain-conf")
finally:
    jev.common.PROJECTS = Path(P)
# separate-git-dir owners whose .git reaches a store through a symlink stay matched
real_stores = os.path.join(T, "real-stores")
os.makedirs(real_stores)
store_link = os.path.join(T, "store-link")
os.symlink(real_stores, store_link)
r_sepln = mkrepo(os.path.join(P, "client", "sepln"))
os.rename(os.path.join(r_sepln, ".git"), os.path.join(real_stores, "sepln.git"))
os.symlink(os.path.join(store_link, "sepln.git"), os.path.join(r_sepln, ".git"))
r_sepln_wt = os.path.join(T, "sepln-wt")
git("-C", r_sepln, "worktree", "add", "-q", r_sepln_wt, "-b", "wt-sepln")
r_sepfile = os.path.join(P, "client", "sepfile")
git("init", "-q", "--separate-git-dir", os.path.join(real_stores, "sepfile.git"), r_sepfile)
git("-C", r_sepfile, "commit", "-q", "--allow-empty", "-m", "init")
wfile(os.path.join(r_sepfile, ".git"), "gitdir: %s\n" % os.path.join(store_link, "sepfile.git"))
r_sepfile_wt = os.path.join(T, "sepfile-wt")
git("-C", r_sepfile, "worktree", "add", "-q", r_sepfile_wt, "-b", "wt-sepfile")
r_open1 = os.path.join(P, "open1")
git("init", "-q", "--separate-git-dir", os.path.join(real_stores, "shared.git"), r_open1)
git("-C", r_open1, "commit", "-q", "--allow-empty", "-m", "init")
wfile(os.path.join(r_open1, ".git"), "gitdir: %s\n" % os.path.join(store_link, "shared.git"))
r_c1 = os.path.join(P, "client", "c1")
os.makedirs(r_c1)
wfile(os.path.join(r_c1, ".git"), "gitdir: %s\n" % os.path.join(real_stores, "shared.git"))
r_o1_wt = os.path.join(T, "o1-wt")
git("-C", r_open1, "worktree", "add", "-q", r_o1_wt, "-b", "wt-o1")
reg_sl = {"repos": dict(REG["repos"], **{"client/sepln": {}, "client/sepfile": {}, "open1": {}, "client/c1": {}})}
expect("sepln-wt", r_sepln_wt, "client/sepln", ("client/sepln",), ("client/sepln", "sepln"), reg=reg_sl)
expect("sepfile-wt", r_sepfile_wt, "client/sepfile", ("client/sepfile",), ("client/sepfile", "sepfile"), reg=reg_sl)
has(r_open1, "open1", "client/c1", "c1", reg=reg_sl)
has(r_c1, "open1", "client/c1", "c1", reg=reg_sl)
has(r_o1_wt, "open1", "client/c1", "c1", reg=reg_sl)

# symlinked nested checkouts keep enclosing checkouts, worktree owners and folder keys
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_notes_nested, "to-open.json"))
shortcut_vn_nested = os.path.join(T, "shortcut-vn-nested")
link_vn_nested = os.path.join(P, "link-vn-nested")
os.symlink(r_notes_nested, shortcut_vn_nested)
os.symlink(r_notes_nested, link_vn_nested)
for tag, pp in (("sym-vn-short", os.path.join(shortcut_vn_nested, "to-open.json")),
                ("sym-vn-proj", os.path.join(link_vn_nested, "to-open.json"))):
    expect(tag, pp, "open", ("open",), ("mynotes", "notes", r_notes_real, "open"))
r_outx_r = mkrepo(os.path.join(T, "out-x", "r"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_outx_r, "to-open.json"))
link_outx_r = os.path.join(P, "link-outx-r")
os.symlink(r_outx_r, link_outx_r)
expect("sym-outx-r", os.path.join(link_outx_r, "to-open.json"), "open", ("open",), ("vaultout", "open"), reg=reg_in)
os.symlink(os.path.join(r_open, "sub"), os.path.join(r_exact_nested, "sub-link"))
has(os.path.join(to_nested, "sub-link", "..", "state.json"), "exact/priv", "priv", "open")
r_sw_nested2 = mkrepo(os.path.join(r_secret_wt, "nested2"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_sw_nested2, "to-open.json"))
shortcut_sw_n = os.path.join(T, "shortcut-sw-n")
os.symlink(r_sw_nested2, shortcut_sw_n)
expect("sym-sw-n", os.path.join(shortcut_sw_n, "to-open.json"), "open", ("open",),
       ("client/secret", "secret", "secret-wt", "open"))
# checkouts pointing to another checkout's .git/.bare dir and empty outside checkouts keep store/enclosing names
r_open_twin = os.path.join(P, "open-twin")
os.makedirs(r_open_twin)
wfile(os.path.join(r_open_twin, ".git"), "gitdir: %s\n" % os.path.join(r_client_secret, ".git"))
r_open_twin_nested = mkrepo(os.path.join(r_open_twin, "nested"))
r_open_twln = os.path.join(P, "open-twln")
os.makedirs(r_open_twln)
os.symlink(os.path.join(r_client_secret, ".git"), os.path.join(r_open_twln, ".git"))
r_open_tw_notes = os.path.join(P, "open-tw-notes")
os.makedirs(r_open_tw_notes)
os.symlink(os.path.join(r_notes_real, ".git"), os.path.join(r_open_tw_notes, ".git"))
r_client_bare = os.path.join(P, "client", "bare")
os.makedirs(r_client_bare)
git("clone", "-q", "--bare", r_open, os.path.join(r_client_bare, ".bare"))
wfile(os.path.join(r_client_bare, ".git"), "gitdir: ./.bare\n")
r_open_twbare = os.path.join(P, "open-twbare")
os.makedirs(r_open_twbare)
wfile(os.path.join(r_open_twbare, ".git"), "gitdir: %s\n" % os.path.join(r_client_bare, ".bare"))
r_sw_inner = mkrepo(os.path.join(r_secret_wt, "inner"))
r_inner1_wt = os.path.join(T, "inner1-wt")
git("-C", r_sw_inner, "worktree", "add", "-q", r_inner1_wt, "-b", "wt-inner1")
os.makedirs(os.path.join(P, "gl9a"))
os.symlink(os.path.join(r_sw_inner, ".git"), os.path.join(P, "gl9a", ".git"))
r_notes_inner = mkrepo(os.path.join(r_notes_out, "inner"))
r_out_inner_wt = os.path.join(T, "out-inner-wt")
git("-C", r_notes_inner, "worktree", "add", "-q", r_out_inner_wt, "-b", "wt-out-inner")
os.makedirs(os.path.join(P, "gl9b"))
os.symlink(os.path.join(r_notes_inner, ".git"), os.path.join(P, "gl9b", ".git"))
reg_tw = {"repos": dict(REG["repos"], **{
    "open-twin": {}, "open-twln": {}, "open-tw-notes": {}, "open-twbare": {}, "gl9a": {}, "gl9b": {},
})}
expect("open-twin", r_open_twin, "open-twin", ("open-twin",), ("client/secret", "secret", "open-twin"), reg=reg_tw)
expect("open-twln", r_open_twln, "open-twln", ("open-twln",), ("client/secret", "secret", "open-twln"), reg=reg_tw)
has(r_open_twin_nested, "client/secret", "secret", "open-twin", reg=reg_tw)
expect("open-tw-notes", r_open_tw_notes, "open-tw-notes", ("open-tw-notes",),
       ("mynotes", "notes", r_notes_real, "open-tw-notes"), reg=reg_tw)
expect("open-twbare", r_open_twbare, "open-twbare", ("open-twbare",), ("client/bare", "bare", "open-twbare"), reg=reg_tw)
expect("gl9a-inner1-wt", r_inner1_wt, "gl9a", ("gl9a",), ("client/secret", "secret", "secret-wt", "gl9a"), reg=reg_tw)
expect("gl9b-out-inner-wt", r_out_inner_wt, "gl9b", ("gl9b",), ("notes", r_notes_out, "gl9b"), reg=reg_tw)
if os.geteuid() != 0:
    sw_git3 = os.path.join(r_secret_wt, ".git")
    os.chmod(sw_git3, 0)
    try:
        for pp in (os.path.join(shortcut_sw_n, "to-open.json"), r_inner1_wt):
            got = jev.named(pp, reg=reg_tw)
            check(got.unknown and got.keys == (), "unreadable enclosing secret-wt .git %s must fail closed: %r" % (pp, got))
    finally:
        os.chmod(sw_git3, 0o644)

# empty outside checkouts, pure .bare repos, dotdot-past-symlink gitdirs, and unlisted symlinked/.git targets
r_empty_sec_wt = os.path.join(T, "empty-sec-wt")
git("-C", r_client_secret, "worktree", "add", "-q", r_empty_sec_wt, "-b", "wt-empty-sec")
r_open_tw_eswt = os.path.join(P, "open-tw-eswt")
os.makedirs(r_open_tw_eswt)
os.symlink(os.path.join(r_empty_sec_wt, ".git"), os.path.join(r_open_tw_eswt, ".git"))
r_open_tw_srv = os.path.join(P, "open-tw-srv")
os.makedirs(r_open_tw_srv)
wfile(os.path.join(r_open_tw_srv, ".git"), "gitdir: %s\n" % os.path.join(r_srv_secret, ".git"))
r_open_tw_srv_ln = os.path.join(P, "open-tw-srv-ln")
os.makedirs(r_open_tw_srv_ln)
os.symlink(os.path.join(r_srv_secret, ".git"), os.path.join(r_open_tw_srv_ln, ".git"))
r_unreg_abs = mkrepo(os.path.join(T, "vault-abs", "conf-empty"))
r_open_tw_unreg_abs = os.path.join(P, "open-tw-unreg-abs")
os.makedirs(r_open_tw_unreg_abs)
wfile(os.path.join(r_open_tw_unreg_abs, ".git"), "gitdir: %s\n" % os.path.join(r_unreg_abs, ".git"))
r_vlt_bhold = os.path.join(T, "vlt", "b-hold")
os.makedirs(r_vlt_bhold)
git("clone", "-q", "--bare", r_open, os.path.join(r_vlt_bhold, ".bare"))
r_open_tw_vltb = os.path.join(P, "open-tw-vltb")
os.makedirs(r_open_tw_vltb)
wfile(os.path.join(r_open_tw_vltb, ".git"), "gitdir: %s\n" % os.path.join(r_vlt_bhold, ".bare"))
r_out_bare = os.path.join(T, "out", "secret-bare")
os.makedirs(r_out_bare)
git("clone", "-q", "--bare", r_open, os.path.join(r_out_bare, ".bare"))
r_open_tw_ob = os.path.join(P, "open-tw-ob")
os.makedirs(r_open_tw_ob)
wfile(os.path.join(r_open_tw_ob, ".git"), "gitdir: %s\n" % os.path.join(r_out_bare, ".bare"))
r_sw_subbare = os.path.join(r_secret_wt, "subbare")
os.makedirs(r_sw_subbare)
git("clone", "-q", "--bare", r_open, os.path.join(r_sw_subbare, ".bare"))
r_open_tw_sw_subbare = os.path.join(P, "open-tw-sw-subbare")
os.makedirs(r_open_tw_sw_subbare)
wfile(os.path.join(r_open_tw_sw_subbare, ".git"), "gitdir: %s\n" % os.path.join(r_sw_subbare, ".bare"))
r_gl9a = os.path.join(P, "gl9a")
r_gl9a_nested = mkrepo(os.path.join(r_gl9a, "nested"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_gl9a, "to-open.json"))
r_gl9b = os.path.join(P, "gl9b")
os.symlink(os.path.join(r_client_secret, "sub"), os.path.join(r_open, "to-sec-sub"))
r_open_tw_dd = os.path.join(P, "open-tw-dd")
os.makedirs(r_open_tw_dd)
wfile(os.path.join(r_open_tw_dd, ".git"), "gitdir: ../open/to-sec-sub/../.git\n")
r_open_tw_dd_ln = os.path.join(P, "open-tw-dd-ln")
os.makedirs(r_open_tw_dd_ln)
os.symlink("../open/to-sec-sub/../.git", os.path.join(r_open_tw_dd_ln, ".git"))
os.symlink(os.path.join(r_open, "sub"), os.path.join(r_client_secret, "to-open-sub"))
r_open_tw_dd_pop = os.path.join(P, "open-tw-dd-pop")
os.makedirs(r_open_tw_dd_pop)
wfile(os.path.join(r_open_tw_dd_pop, ".git"), "gitdir: ../client/secret/to-open-sub/../.git\n")
r_open_tw_cl = os.path.join(P, "open-tw-cl")
os.makedirs(r_open_tw_cl)
wfile(os.path.join(r_open_tw_cl, ".git"), "gitdir: %s\n" % os.path.join(P, "client", "linked-repo", ".git"))
r_open_tw_cl_ln = os.path.join(P, "open-tw-cl-ln")
os.makedirs(r_open_tw_cl_ln)
os.symlink(os.path.join(P, "client", "linked-repo", ".git"), os.path.join(r_open_tw_cl_ln, ".git"))
r_foo_empty = mkrepo(os.path.join(T, "elsewhere", "foo-empty"))
os.symlink(r_foo_empty, os.path.join(P, "client", "linked-empty"))
r_open_tw_cle = os.path.join(P, "open-tw-cle")
os.makedirs(r_open_tw_cle)
wfile(os.path.join(r_open_tw_cle, ".git"), "gitdir: %s\n" % os.path.join(P, "client", "linked-empty", ".git"))
r_unlisted_sep = mkrepo(os.path.join(P, "client", "unlisted-sep"))
u_store = os.path.join(T, "gits", "u.git")
os.rename(os.path.join(r_unlisted_sep, ".git"), u_store)
os.symlink(u_store, os.path.join(r_unlisted_sep, ".git"))
r_open_tw_usep = os.path.join(P, "open-tw-usep")
os.makedirs(r_open_tw_usep)
os.symlink(os.path.join(r_unlisted_sep, ".git"), os.path.join(r_open_tw_usep, ".git"))
r_open_tw_usep_f = os.path.join(P, "open-tw-usep-f")
os.makedirs(r_open_tw_usep_f)
wfile(os.path.join(r_open_tw_usep_f, ".git"), "gitdir: %s\n" % os.path.join(r_unlisted_sep, ".git"))
r_open_tw_plain = os.path.join(P, "open-tw-plain")
os.makedirs(r_open_tw_plain)
wfile(os.path.join(r_open_tw_plain, ".git"), "gitdir: %s\n" % os.path.join(r_plain_subrepo, ".git"))
reg_tw2 = {"repos": dict(reg_tw["repos"], **{
    "vkey": {}, "gl9": {}, "open-tw-eswt": {}, "open-tw-srv": {}, "open-tw-srv-ln": {},
    "open-tw-unreg-abs": {}, "open-tw-vltb": {}, "open-tw-ob": {}, "open-tw-sw-subbare": {},
    "open-tw-dd": {}, "open-tw-dd-ln": {}, "open-tw-dd-pop": {}, "open-tw-cl": {}, "open-tw-cl-ln": {},
    "open-tw-cle": {}, "open-tw-usep": {}, "open-tw-usep-f": {}, "open-tw-plain": {},
})}
expect("open-tw-eswt", r_open_tw_eswt, "open-tw-eswt", ("open-tw-eswt",),
       ("client/secret", "secret", "empty-sec-wt", "open-tw-eswt"), reg=reg_tw2)
expect("open-tw-srv", r_open_tw_srv, "open-tw-srv", ("open-tw-srv",), (r_srv_secret, "secret", "open-tw-srv"), reg=reg_tw2)
expect("open-tw-srv-ln", r_open_tw_srv_ln, "open-tw-srv-ln", ("open-tw-srv-ln",), (r_srv_secret, "secret", "open-tw-srv-ln"), reg=reg_tw2)
expect("open-tw-unreg-abs", r_open_tw_unreg_abs, "open-tw-unreg-abs", ("open-tw-unreg-abs",),
       (r_unreg_abs, "conf-empty", "open-tw-unreg-abs"), reg=reg_tw2)
expect("gl9-self", os.path.join(P, "gl9"), "gl9", ("gl9",), ("vkey", "vlt", "inner", r_vlt_inner, "gl9"), reg=reg_tw2)
expect("open-tw-vltb", r_open_tw_vltb, "open-tw-vltb", ("open-tw-vltb",), ("vkey", "vlt", r_vlt_bhold, "b-hold", "open-tw-vltb"), reg=reg_tw2)
expect("open-tw-ob", r_open_tw_ob, "open-tw-ob", ("open-tw-ob",), (r_out_bare, "secret-bare", "open-tw-ob"), reg=reg_tw2)
expect("open-tw-sw-subbare", r_open_tw_sw_subbare, "open-tw-sw-subbare", ("open-tw-sw-subbare",),
       ("client/secret", "secret", "secret-wt", r_sw_subbare, "subbare", "open-tw-sw-subbare"), reg=reg_tw2)
expect("gl9a-self", r_gl9a, "gl9a", ("gl9a",), ("client/secret", "secret", "secret-wt", "inner", "gl9a"), reg=reg_tw2)
for pp in (r_gl9a_nested, os.path.join(r_gl9a, "to-open.json"), os.path.join(r_gl9a, "gone.json")):
    has(pp, "client/secret", "secret", "secret-wt", "inner", reg=reg_tw2)
expect("gl9b-self", r_gl9b, "gl9b", ("gl9b",), ("notes", r_notes_out, "inner", "gl9b"), reg=reg_tw2)
expect("open-tw-dd", r_open_tw_dd, "open-tw-dd", ("open-tw-dd",), ("client/secret", "secret", "open-tw-dd"), reg=reg_tw2)
expect("open-tw-dd-ln", r_open_tw_dd_ln, "open-tw-dd-ln", ("open-tw-dd-ln",), ("client/secret", "secret", "open-tw-dd-ln"), reg=reg_tw2)
expect("open-tw-dd-pop", r_open_tw_dd_pop, "open-tw-dd-pop", ("open-tw-dd-pop",), ("client/secret", "secret", "open", "open-tw-dd-pop"), reg=reg_tw2)
has(r_secret_wt, "open-tw-dd", "open-tw-dd-ln", reg=reg_tw2)
expect("open-tw-cl", r_open_tw_cl, "open-tw-cl", ("open-tw-cl",),
       ("client/linked-repo", "linked-repo", r_foo_real, "foo", "open-tw-cl"), reg=reg_tw2)
expect("open-tw-cl-ln", r_open_tw_cl_ln, "open-tw-cl-ln", ("open-tw-cl-ln",),
       ("client/linked-repo", "linked-repo", r_foo_real, "foo", "open-tw-cl-ln"), reg=reg_tw2)
expect("open-tw-cle", r_open_tw_cle, "open-tw-cle", ("open-tw-cle",),
       ("client/linked-empty", "linked-empty", r_foo_empty, "foo-empty", "open-tw-cle"), reg=reg_tw2)
expect("open-tw-usep", r_open_tw_usep, "open-tw-usep", ("open-tw-usep",),
       ("client/unlisted-sep", "unlisted-sep", "open-tw-usep"), reg=reg_tw2)
expect("open-tw-usep-f", r_open_tw_usep_f, "open-tw-usep-f", ("open-tw-usep-f",),
       ("client/unlisted-sep", "unlisted-sep", "open-tw-usep-f"), reg=reg_tw2)
expect("open-tw-plain", r_open_tw_plain, "open-tw-plain", ("open-tw-plain",),
       ("client/plain-conf", "client/plain-conf/subrepo", "subrepo", "open-tw-plain"), reg=reg_tw2)
if os.geteuid() != 0:
    eswt_git = os.path.join(r_empty_sec_wt, ".git")
    os.chmod(eswt_git, 0)
    try:
        got = jev.named(r_open_tw_eswt, reg=reg_tw2)
        check(got.unknown and got.keys == (), "mode-0000 empty-sec-wt .git must fail closed: %r" % (got,))
    finally:
        os.chmod(eswt_git, 0o644)
    sw_git4 = os.path.join(r_secret_wt, ".git")
    os.chmod(sw_git4, 0)
    try:
        for pp in (r_gl9a, r_gl9a_nested, os.path.join(r_gl9a, "to-open.json"),
                   os.path.join(r_gl9a, "gone.json"), r_open_tw_sw_subbare):
            got = jev.named(pp, reg=reg_tw2)
            check(got.unknown and got.keys == (), "mode-0000 secret-wt .git %s must fail closed: %r" % (pp, got))
    finally:
        os.chmod(sw_git4, 0o644)

# symlinked PROJECTS ceilings, interior/exterior to-proj links, and PROJECTS/.git worktree / .bare (R2)
lacks(os.path.join(proj_link, "open"), "allp", P, "projects", reg=reg_allp)
f_newthing = wfile(os.path.join(P, "newthing", "notes.json"))
os.symlink(P, os.path.join(P, "client", "plain-conf", "to-proj"))
os.symlink(P, os.path.join(r_client_secret, "to-proj"))
h_git_tmp = os.path.join(H, ".git")
os.makedirs(h_git_tmp)
jev.common.PROJECTS = Path(sym_proj)
try:
    lacks(os.path.join(sym_proj, "open"), H, os.path.basename(H), reg={"repos": {"open": {}}})
    lacks(os.path.join(sym_proj, "open"), "allp", P, "projects", H, os.path.basename(H), T, os.path.basename(T),
          reg=reg_allp)
    has(os.path.join(sym_proj, "client", "plain-conf", "to-proj", "newthing", "notes.json"),
        "client/plain-conf", "plain-conf")
finally:
    shutil.rmtree(h_git_tmp)
    jev.common.PROJECTS = Path(P)
if os.geteuid() != 0:
    wfile(h_git_tmp, "gitdir: /nonexistent\n")
    os.chmod(h_git_tmp, 0)
    jev.common.PROJECTS = Path(sym_proj)
    try:
        expect("sym-proj-hgit-0000", os.path.join(sym_proj, "open"), "open", ("open",), ("open",),
               reg={"repos": {"open": {}}})
    finally:
        os.chmod(h_git_tmp, 0o644)
        os.unlink(h_git_tmp)
        jev.common.PROJECTS = Path(P)
nested_sym_proj = os.path.join(T, "my-projects", "u", "my-projects")
os.makedirs(os.path.dirname(nested_sym_proj))
os.symlink(P, nested_sym_proj)
jev.common.PROJECTS = Path(nested_sym_proj)
try:
    expect("nested-sym-proj-missing", os.path.join(nested_sym_proj, "gone"), "gone", ("gone",), ("gone",),
           reg={"repos": {"gone": {}}})
finally:
    jev.common.PROJECTS = Path(P)
p_git_dir = os.path.join(P, ".git")
git("init", "-q", P)
git("-C", P, "commit", "-q", "--allow-empty", "-m", "p-root")
r_wt_of_p = os.path.join(P, "wt-of-p")
git("-C", P, "worktree", "add", "-q", r_wt_of_p, "-b", "wt-p")
try:
    expect("sec-to-proj-pgit", os.path.join(r_client_secret, "to-proj", "open", "state.json"),
           "open", ("open",), ("client/secret", "secret", "open"), (P, "projects"))
    n_wtp = expect("wt-of-p", r_wt_of_p, "wt-of-p", (), ("wt-of-p",), ("allp", P, "projects"), reg=reg_allp)
    check(n_wtp.checkout == r_wt_of_p, "wt-of-p checkout must be itself: %r" % (n_wtp,))
finally:
    shutil.rmtree(r_wt_of_p)
    shutil.rmtree(p_git_dir)
r_client_s_pbare = os.path.join(P, "client", "s")
p_bare_dir = os.path.join(P, ".bare")
git("init", "-q", "--separate-git-dir", p_bare_dir, r_client_s_pbare)
git("-C", r_client_s_pbare, "commit", "-q", "--allow-empty", "-m", "s-pbare")
r_s_wt = os.path.join(T, "s-wt")
git("-C", r_client_s_pbare, "worktree", "add", "-q", r_s_wt, "-b", "wt-s-pbare")
try:
    n_swt = expect("s-wt-pbare", r_s_wt, "client/s", ("client/s",), ("client/s", "s"),
                   reg={"repos": {"client/s": {}}})
    check(n_swt.checkout == r_client_s_pbare, "s-wt checkout must be client/s: %r" % (n_swt,))
finally:
    shutil.rmtree(r_s_wt)
    shutil.rmtree(p_bare_dir)

# commondir, bare/submodule/worktree gitdir targets, and unreadable/looping .git symlinks
sec_wt_gd = os.path.join(r_client_secret, ".git", "worktrees", "secret-wt")
r_open_forged_wt = os.path.join(P, "open-forged-wt")
os.makedirs(r_open_forged_wt)
wfile(os.path.join(r_open_forged_wt, ".git"), "gitdir: %s\n" % sec_wt_gd)
r_open_gitlink_wt = os.path.join(P, "open-gitlink-wt")
os.makedirs(r_open_gitlink_wt)
os.symlink(sec_wt_gd, os.path.join(r_open_gitlink_wt, ".git"))
r_open_hard_sec = os.path.join(P, "open-hard-sec")
os.makedirs(r_open_hard_sec)
os.link(os.path.join(r_secret_wt, ".git"), os.path.join(r_open_hard_sec, ".git"))
r_open_fl = os.path.join(P, "open-fl")
os.makedirs(os.path.join(r_open_fl, "fake-wt"))
wfile(os.path.join(r_open_fl, ".git"), "gitdir: ./fake-wt\n")
wfile(os.path.join(r_open_fl, "fake-wt", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_fl, "fake-wt", "commondir"), os.path.join(r_client_secret, ".git") + "\n")
r_open_forged_st = os.path.join(P, "open-forged-st")
os.makedirs(r_open_forged_st)
wfile(os.path.join(r_open_forged_st, ".git"), "gitdir: %s\n" % os.path.join(store, "worktrees", "stored-wt"))
git("clone", "-q", "--bare", r_open, os.path.join(r_client_secret, "store.git"))
r_open_tw_insec = os.path.join(P, "open-tw-insec")
os.makedirs(r_open_tw_insec)
wfile(os.path.join(r_open_tw_insec, ".git"), "gitdir: %s\n" % os.path.join(r_client_secret, "store.git"))
r_sec_awt = os.path.join(r_client_secret, WT, "t")
git("-C", r_client_secret, "worktree", "add", "-q", r_sec_awt, "-b", "wt-sec-awt")
git("clone", "-q", "--bare", r_open, os.path.join(r_sec_awt, "bare.git"))
r_open_awt_bare = os.path.join(P, "open-awt-bare")
os.makedirs(r_open_awt_bare)
wfile(os.path.join(r_open_awt_bare, ".git"), "gitdir: %s\n" % os.path.join(r_sec_awt, "bare.git"))
git("-C", r_client_secret, "submodule", "-q", "add", r_sub_src, "vendor/sub")
r_open_mod_ref = os.path.join(P, "open-mod-ref")
os.makedirs(r_open_mod_ref)
wfile(os.path.join(r_open_mod_ref, ".git"),
      "gitdir: %s\n" % os.path.join(r_client_secret, ".git", "modules", "vendor", "sub"))
git("clone", "-q", "--bare", r_open, os.path.join(T, "vlt", "sub", "repo.git"))
r_open_vlt_bare = os.path.join(P, "open-vlt-bare")
os.makedirs(r_open_vlt_bare)
wfile(os.path.join(r_open_vlt_bare, ".git"), "gitdir: %s\n" % os.path.join(T, "vlt", "sub", "repo.git"))
r_client_secret_bare = os.path.join(P, "client", "secret.git")
git("clone", "-q", "--bare", r_open, r_client_secret_bare)
r_open_bare_ref = os.path.join(P, "open-bare-ref")
os.makedirs(r_open_bare_ref)
wfile(os.path.join(r_open_bare_ref, ".git"), "gitdir: %s\n" % r_client_secret_bare)
git("clone", "-q", "--bare", r_open, os.path.join(r_secret_wt, "bare.git"))
r_open_sw_bare = os.path.join(P, "open-sw-bare")
os.makedirs(r_open_sw_bare)
wfile(os.path.join(r_open_sw_bare, ".git"), "gitdir: %s\n" % os.path.join(r_secret_wt, "bare.git"))
loop_a, loop_b = os.path.join(T, "git-loop-a"), os.path.join(T, "git-loop-b")
os.symlink(loop_b, loop_a)
os.symlink(loop_a, loop_b)
r_open_tw_loop_ln = os.path.join(P, "open-tw-loop-ln")
os.makedirs(r_open_tw_loop_ln)
os.symlink(loop_a, os.path.join(r_open_tw_loop_ln, ".git"))
reg_tw3 = {"repos": dict(reg_tw2["repos"], **{
    "open-forged-wt": {}, "open-gitlink-wt": {}, "open-hard-sec": {}, "open-fl": {},
    "client/stored": {}, "open-forged-st": {}, "open-tw-insec": {}, "open-awt-bare": {},
    "open-mod-ref": {}, "open-vlt-bare": {}, "client/secret.git": {}, "open-bare-ref": {},
    "open-sw-bare": {}, "open-tw-loop-ln": {}, "open-tw-locked": {}, "open-tw-dd-l": {}, "open-fl-locked": {},
})}
try:
    expect("open-forged-wt", r_open_forged_wt, "open-forged-wt", ("open-forged-wt",),
           ("client/secret", "secret", "open-forged-wt"), reg=reg_tw3)
    expect("open-gitlink-wt", r_open_gitlink_wt, "open-gitlink-wt", ("open-gitlink-wt",),
           ("client/secret", "secret", "open-gitlink-wt"), reg=reg_tw3)
    expect("open-hard-sec", r_open_hard_sec, "open-hard-sec", ("open-hard-sec",),
           ("client/secret", "secret", "open-hard-sec"), reg=reg_tw3)
    expect("open-fl", r_open_fl, "open-fl", ("open-fl",), ("client/secret", "secret", "open-fl"), reg=reg_tw3)
    expect("open-forged-st", r_open_forged_st, "open-forged-st", ("open-forged-st",),
           ("client/stored", "stored", "open-forged-st"), reg=reg_tw3)
    expect("open-tw-insec", r_open_tw_insec, "open-tw-insec", ("open-tw-insec",),
           ("client/secret", "secret", "open-tw-insec"), reg=reg_tw3)
    expect("open-awt-bare", r_open_awt_bare, "open-awt-bare", ("open-awt-bare",),
           ("client/secret", "secret", "open-awt-bare"), reg=reg_tw3)
    expect("open-mod-ref", r_open_mod_ref, "open-mod-ref", ("open-mod-ref",),
           ("client/secret", "secret", "open-mod-ref"), reg=reg_tw3)
    expect("open-vlt-bare", r_open_vlt_bare, "open-vlt-bare", ("open-vlt-bare",),
           ("vkey", "vlt", "open-vlt-bare"), reg=reg_tw3)
    expect("open-bare-ref", r_open_bare_ref, "open-bare-ref", ("open-bare-ref",),
           ("client/secret.git", "secret.git", "open-bare-ref"), reg=reg_tw3)
    expect("open-sw-bare", r_open_sw_bare, "open-sw-bare", ("open-sw-bare",),
           ("client/secret", "secret", "secret-wt", "open-sw-bare"), reg=reg_tw3)
    expect("open-tw-loop-ln", r_open_tw_loop_ln, None, (), unknown=True, reg=reg_tw3)
finally:
    os.unlink(os.path.join(r_open_hard_sec, ".git"))
if os.geteuid() != 0:
    sec_wt_cd = os.path.join(sec_wt_gd, "commondir")
    os.chmod(sec_wt_cd, 0)
    try:
        got = jev.named(r_open_gitlink_wt, reg=reg_tw3)
        check(got.unknown and got.keys == (), "mode-0000 commondir on open-gitlink-wt must fail closed: %r" % (got,))
    finally:
        os.chmod(sec_wt_cd, 0o644)
    sw_git5 = os.path.join(r_secret_wt, ".git")
    os.chmod(sw_git5, 0)
    try:
        got = jev.named(r_open_sw_bare, reg=reg_tw3)
        check(got.unknown and got.keys == (), "mode-0000 secret-wt .git on open-sw-bare must fail closed: %r" % (got,))
    finally:
        os.chmod(sw_git5, 0o644)
    locked_dir = os.path.join(T, "locked-dir")
    os.makedirs(os.path.join(locked_dir, "sub"))
    r_open_tw_locked = os.path.join(P, "open-tw-locked")
    os.makedirs(r_open_tw_locked)
    os.symlink(os.path.join(locked_dir, "alias"), os.path.join(r_open_tw_locked, ".git"))
    r_open_tw_dd_l = os.path.join(P, "open-tw-dd-l")
    os.makedirs(r_open_tw_dd_l)
    os.symlink(os.path.join(locked_dir, "sub", "..", "..", "acct-h", "projects", "open", ".git"),
               os.path.join(r_open_tw_dd_l, ".git"))
    r_open_fl_locked = os.path.join(P, "open-fl-locked")
    os.makedirs(os.path.join(r_open_fl_locked, "fake-wt"))
    wfile(os.path.join(r_open_fl_locked, ".git"), "gitdir: ./fake-wt\n")
    wfile(os.path.join(r_open_fl_locked, "fake-wt", "commondir"), os.path.join(locked_dir, "secret.git") + "\n")
    os.chmod(locked_dir, 0)
    try:
        for tag, pp in (("open-tw-locked", r_open_tw_locked), ("open-tw-dd-l", r_open_tw_dd_l),
                        ("open-fl-locked", r_open_fl_locked)):
            got = jev.named(pp, reg=reg_tw3)
            check(got.unknown and got.keys == (), "%s must fail closed: %r" % (tag, got))
    finally:
        os.chmod(locked_dir, 0o755)

# multi-level .. past symlink in _key_resolves_to(allow_dotdot=True) with R4 mount safety
os.makedirs(os.path.join(T, "deep-a", "deep-b"))
os.symlink(os.path.join(T, "deep-a", "deep-b"), os.path.join(T, "link-ab"))
r_dd2_owner = os.path.join(P, "client", "dd2-owner")
dd2_store = os.path.join(T, "dd2-store.git")
git("init", "-q", "--separate-git-dir", dd2_store, r_dd2_owner)
git("-C", r_dd2_owner, "commit", "-q", "--allow-empty", "-m", "dd2")
wfile(os.path.join(r_dd2_owner, ".git"), "gitdir: %s\n" % os.path.join(T, "link-ab", "..", "..", "dd2-store.git"))
r_dd2_wt = os.path.join(T, "dd2-wt")
git("-C", r_dd2_owner, "worktree", "add", "-q", r_dd2_wt, "-b", "wt-dd2")
os.makedirs(os.path.join(T, "st2", "a", "b"))
os.symlink(os.path.join(T, "st2", "a", "b"), os.path.join(r_open, "to-st2-ab"))
r_sep_dd2 = os.path.join(P, "client", "sep-dd2")
st2_store = os.path.join(T, "st2", "s.git")
git("init", "-q", "--separate-git-dir", st2_store, r_sep_dd2)
git("-C", r_sep_dd2, "commit", "-q", "--allow-empty", "-m", "sep-dd2")
wfile(os.path.join(r_sep_dd2, ".git"), "gitdir: ../../open/to-st2-ab/../../s.git\n")
r_sep_dd2_wt = os.path.join(T, "sep-dd2-wt")
git("-C", r_sep_dd2, "worktree", "add", "-q", r_sep_dd2_wt, "-b", "wt-sep-dd2")
os.makedirs(os.path.join(r_client_secret, "a", "b"))
os.symlink(os.path.join(r_client_secret, "a", "b"), os.path.join(r_open, "to-sec-ab"))
r_open_tw_dd2 = os.path.join(P, "open-tw-dd2")
os.makedirs(r_open_tw_dd2)
wfile(os.path.join(r_open_tw_dd2, ".git"), "gitdir: ../open/to-sec-ab/../../.git\n")
r_client_dd2 = os.path.join(P, "client", "dd2")
os.makedirs(r_client_dd2)
wfile(os.path.join(r_client_dd2, ".git"), "gitdir: ../../open/to-sec-ab/../../.git\n")
reg_dd2 = {"repos": dict(REG["repos"], **{
    "client/dd2-owner": {}, "client/sep-dd2": {}, "open-tw-dd2": {}, "client/dd2": {},
})}
expect("dd2-wt", r_dd2_wt, "client/dd2-owner", ("client/dd2-owner",),
       ("client/dd2-owner", "dd2-owner"), reg=reg_dd2)
expect("sep-dd2-wt", r_sep_dd2_wt, "client/sep-dd2", ("client/sep-dd2",),
       ("client/sep-dd2", "sep-dd2"), reg=reg_dd2)
has(r_secret_wt, "open-tw-dd2", "client/dd2", "dd2", reg=reg_dd2)
# R4 mount-safety with allow_dotdot=True: insufficient .. never descends into an off-target mount
seen_dd = []
real_readlink_dd = jev.os.readlink
def spy_readlink_dd(p):
    seen_dd.append(p)
    return real_readlink_dd(p)
jev.os.readlink = spy_readlink_dd
try:
    check(not jev._key_resolves_to(os.path.join(P, "away", "..", ".git"),
                                   os.path.join(r_open, ".git"), P, same_inode=True, allow_dotdot=True),
          "insufficient .. past off-target link must not match")
    check(all("deep" not in p and "repo" not in p for p in seen_dd),
          "allow_dotdot descended into off-target link: %r" % (seen_dd,))
finally:
    jev.os.readlink = real_readlink_dd

# symlinked commondir, directory-.git commondir, .git symlink to gitfile, and bare-repo _main_of ownership
cd_file = wfile(os.path.join(T, "cd-file"), os.path.join(r_client_secret, ".git") + "\n")
r_open_symcd = os.path.join(P, "open-symcd")
os.makedirs(os.path.join(r_open_symcd, "fake-wt"))
wfile(os.path.join(r_open_symcd, ".git"), "gitdir: ./fake-wt\n")
wfile(os.path.join(r_open_symcd, "fake-wt", "HEAD"), "ref: refs/heads/main\n")
os.symlink(cd_file, os.path.join(r_open_symcd, "fake-wt", "commondir"))
cd_file_rel = wfile(os.path.join(T, "elsewhere", "cdfile-rel"), "../../client/secret/.git\n")
r_open_cd_sym_rel = os.path.join(P, "open-cd-sym-rel")
os.makedirs(os.path.join(r_open_cd_sym_rel, "fake-wt"))
wfile(os.path.join(r_open_cd_sym_rel, ".git"), "gitdir: ./fake-wt\n")
wfile(os.path.join(r_open_cd_sym_rel, "fake-wt", "HEAD"), "ref: refs/heads/main\n")
os.symlink(cd_file_rel, os.path.join(r_open_cd_sym_rel, "fake-wt", "commondir"))
r_open_symcd_loop = os.path.join(P, "open-symcd-loop")
os.makedirs(os.path.join(r_open_symcd_loop, "fake-wt"))
wfile(os.path.join(r_open_symcd_loop, ".git"), "gitdir: ./fake-wt\n")
os.symlink(loop_a, os.path.join(r_open_symcd_loop, "fake-wt", "commondir"))
r_open_dircd = os.path.join(P, "open-dircd")
os.makedirs(os.path.join(r_open_dircd, ".git"))
wfile(os.path.join(r_open_dircd, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_dircd, ".git", "commondir"), os.path.join(r_client_secret, ".git") + "\n")
r_open_dircd_nested = mkrepo(os.path.join(r_open_dircd, "nested"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_open_dircd, "to-open.json"))
r_open_dircd_rel = os.path.join(P, "open-dircd-rel")
os.makedirs(os.path.join(r_open_dircd_rel, ".git"))
wfile(os.path.join(r_open_dircd_rel, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_dircd_rel, ".git", "commondir"), "../../client/secret/.git\n")
r_open_dircd_notes = os.path.join(P, "open-dircd-notes")
os.makedirs(os.path.join(r_open_dircd_notes, ".git"))
wfile(os.path.join(r_open_dircd_notes, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_dircd_notes, ".git", "commondir"), os.path.join(r_notes_real, ".git") + "\n")
r_open_dir_st = os.path.join(P, "open-dir-st")
os.makedirs(os.path.join(r_open_dir_st, ".git"))
wfile(os.path.join(r_open_dir_st, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_dir_st, ".git", "commondir"), store + "\n")
ptr_file = wfile(os.path.join(T, "ptrs", "my-gitfile"), "gitdir: %s\n" % os.path.join(r_client_secret, ".git"))
r_open_symfile = os.path.join(P, "open-symfile")
os.makedirs(r_open_symfile)
os.symlink(ptr_file, os.path.join(r_open_symfile, ".git"))
r_open_self_sym = os.path.join(P, "open-self-sym")
os.makedirs(r_open_self_sym)
wfile(os.path.join(r_open_self_sym, "my-gitfile"), "gitdir: ../client/secret/.git\n")
os.symlink("./my-gitfile", os.path.join(r_open_self_sym, ".git"))
r_client_unlisted_app = mkrepo(os.path.join(P, "client", "unlisted-app"))
os.makedirs(os.path.join(T, "eswt-u"))
wfile(os.path.join(T, "eswt-u", ".git"), "gitdir: ../client/unlisted-app/.git\n")
r_open_eswt_u = os.path.join(P, "open-eswt-u")
os.makedirs(r_open_eswt_u)
os.symlink(os.path.join(T, "eswt-u", ".git"), os.path.join(r_open_eswt_u, ".git"))
ptr_bare = wfile(os.path.join(T, "ptrs", ".bare"), "gitdir: %s\n" % os.path.join(r_client_secret, ".git"))
r_open_ptr_bare = os.path.join(P, "open-ptr-bare")
os.makedirs(r_open_ptr_bare)
os.symlink(ptr_bare, os.path.join(r_open_ptr_bare, ".git"))
ptr_rel_co = wfile(os.path.join(T, "ptrs", "rel-co"), "gitdir: ../client/secret/.git\n")
r_open_ptr_rel_co = os.path.join(P, "open-ptr-rel-co")
os.makedirs(r_open_ptr_rel_co)
os.symlink(ptr_rel_co, os.path.join(r_open_ptr_rel_co, ".git"))
sub_gitfile = wfile(os.path.join(r_open, "sub", ".git"), "gitdir: ../client/secret/.git\n")
r_open_tw_rel = os.path.join(P, "open-tw-rel")
os.makedirs(r_open_tw_rel)
os.symlink(sub_gitfile, os.path.join(r_open_tw_rel, ".git"))
r_unlisted_bare = os.path.join(P, "unlisted-bare.git")
git("clone", "-q", "--bare", r_open, r_unlisted_bare)
r_ub_wt = os.path.join(T, "ub-wt")
git("-C", r_unlisted_bare, "worktree", "add", "-q", r_ub_wt, "-b", "wt-ub")
r_gitlink_ub = os.path.join(P, "gitlink-ub")
os.makedirs(r_gitlink_ub)
os.symlink(r_unlisted_bare, os.path.join(r_gitlink_ub, ".git"))
r_bare_reg = os.path.join(P, "client", "bare-reg.git")
git("clone", "-q", "--bare", r_open, r_bare_reg)
r_br_wt = os.path.join(T, "br-wt")
git("-C", r_bare_reg, "worktree", "add", "-q", r_br_wt, "-b", "wt-br")
r_gitlink_br = os.path.join(P, "gitlink-br")
os.makedirs(r_gitlink_br)
os.symlink(r_bare_reg, os.path.join(r_gitlink_br, ".git"))
r_abs_bare = os.path.join(T, "abs-bare.git")
git("clone", "-q", "--bare", r_open, r_abs_bare)
r_ab_wt = os.path.join(T, "ab-wt")
git("-C", r_abs_bare, "worktree", "add", "-q", r_ab_wt, "-b", "wt-ab")
r_gitlink_ab = os.path.join(P, "gitlink-ab")
os.makedirs(r_gitlink_ab)
os.symlink(r_abs_bare, os.path.join(r_gitlink_ab, ".git"))
reg_tw4 = {"repos": dict(reg_tw3["repos"], **{
    "open-symcd": {}, "open-cd-sym-rel": {}, "open-symcd-loop": {}, "open-symcd-000": {},
    "open-dircd": {}, "open-dircd-rel": {}, "open-dircd-notes": {}, "open-dir-st": {},
    "open-symfile": {}, "open-self-sym": {}, "open-eswt-u": {}, "open-ptr-bare": {},
    "open-ptr-rel-co": {}, "open-tw-rel": {},
    "gitlink-ub": {}, "client/bare-reg.git": {}, "gitlink-br": {}, r_abs_bare: {}, "gitlink-ab": {},
})}
try:
    expect("open-symcd", r_open_symcd, "open-symcd", ("open-symcd",),
           ("client/secret", "secret", "open-symcd"), reg=reg_tw4)
    expect("open-cd-sym-rel", r_open_cd_sym_rel, "open-cd-sym-rel", ("open-cd-sym-rel",),
           ("client/secret", "secret", "open-cd-sym-rel"), reg=reg_tw4)
    expect("open-symcd-loop", r_open_symcd_loop, None, (), unknown=True, reg=reg_tw4)
    st_wt_cd = os.path.join(store, "worktrees", "stored-wt", "commondir")
    st_wt_cd_real = st_wt_cd + ".real"
    os.rename(st_wt_cd, st_wt_cd_real)
    os.symlink("commondir.real", st_wt_cd)
    try:
        has(r_stored_wt, "client/stored", "stored", reg=reg_tw4)
        has(r_open_forged_st, "client/stored", "stored", reg=reg_tw4)
    finally:
        os.unlink(st_wt_cd)
        os.rename(st_wt_cd_real, st_wt_cd)
    expect("open-dircd", r_open_dircd, "open-dircd", ("open-dircd",),
           ("client/secret", "secret", "open-dircd"), reg=reg_tw4)
    expect("open-dircd-rel", r_open_dircd_rel, "open-dircd-rel", ("open-dircd-rel",),
           ("client/secret", "secret", "open-dircd-rel"), reg=reg_tw4)
    for pp in (r_open_dircd_nested, os.path.join(r_open_dircd, "to-open.json"),
               os.path.join(r_open_dircd, "gone.json")):
        has(pp, "client/secret", "secret", reg=reg_tw4)
    expect("open-dircd-notes", r_open_dircd_notes, "open-dircd-notes", ("open-dircd-notes",),
           ("mynotes", "notes", "open-dircd-notes"), reg=reg_tw4)
    expect("open-dir-st", r_open_dir_st, "open-dir-st", ("open-dir-st",),
           ("client/stored", "stored", "open-dir-st"), reg=reg_tw4)
    expect("open-symfile", r_open_symfile, "open-symfile", ("open-symfile",),
           ("client/secret", "secret", "open-symfile"), reg=reg_tw4)
    expect("open-self-sym", r_open_self_sym, "open-self-sym", ("open-self-sym",),
           ("client/secret", "secret", "open-self-sym"), reg=reg_tw4)
    expect("open-eswt-u", r_open_eswt_u, "open-eswt-u", ("open-eswt-u",),
           ("client/unlisted-app", "unlisted-app", "open-eswt-u"), reg=reg_tw4)
    expect("open-ptr-bare", r_open_ptr_bare, "open-ptr-bare", ("open-ptr-bare",),
           ("client/secret", "secret", "open-ptr-bare"), reg=reg_tw4)
    expect("open-ptr-rel-co", r_open_ptr_rel_co, "open-ptr-rel-co", ("open-ptr-rel-co",),
           ("client/secret", "secret", "open-ptr-rel-co"), reg=reg_tw4)
    expect("open-tw-rel", r_open_tw_rel, "open-tw-rel", ("open-tw-rel",),
           ("client/secret", "secret", "open-tw-rel"), reg=reg_tw4)
    n_ub = expect("unlisted-bare-wt", r_ub_wt, "unlisted-bare.git", (),
                  ("unlisted-bare.git", "gitlink-ub"), reg=reg_tw4)
    check(n_ub.checkout == r_unlisted_bare, "ub-wt checkout must stay unlisted-bare.git: %r" % (n_ub,))
    n_br = expect("bare-reg-wt", r_br_wt, "client/bare-reg.git", ("client/bare-reg.git",),
                  ("client/bare-reg.git", "bare-reg.git", "gitlink-br"), reg=reg_tw4)
    check(n_br.checkout == r_bare_reg, "br-wt checkout must stay bare-reg.git: %r" % (n_br,))
    n_ab = expect("abs-bare-wt", r_ab_wt, "abs-bare.git", (r_abs_bare,),
                  (r_abs_bare, "abs-bare.git", "gitlink-ab"), reg=reg_tw4)
    check(n_ab.checkout == r_abs_bare, "ab-wt checkout must stay abs-bare.git: %r" % (n_ab,))
finally:
    os.unlink(sub_gitfile)
if os.geteuid() != 0:
    cd_file_000 = wfile(os.path.join(T, "cd-file-000"), os.path.join(r_client_secret, ".git") + "\n")
    r_open_symcd_000 = os.path.join(P, "open-symcd-000")
    os.makedirs(os.path.join(r_open_symcd_000, "fake-wt"))
    wfile(os.path.join(r_open_symcd_000, ".git"), "gitdir: ./fake-wt\n")
    os.symlink(cd_file_000, os.path.join(r_open_symcd_000, "fake-wt", "commondir"))
    os.chmod(cd_file_000, 0)
    try:
        got = jev.named(r_open_symcd_000, reg=reg_tw4)
        check(got.unknown and got.keys == (), "mode-0000 sym commondir must fail closed: %r" % (got,))
    finally:
        os.chmod(cd_file_000, 0o644)
    dircd_cd = os.path.join(r_open_dircd, ".git", "commondir")
    os.chmod(dircd_cd, 0)
    try:
        got = jev.named(r_open_dircd, reg=reg_tw4)
        check(got.unknown and got.keys == (), "mode-0000 .git/commondir must fail closed: %r" % (got,))
    finally:
        os.chmod(dircd_cd, 0o644)
    dircd_git = os.path.join(r_open_dircd, ".git")
    os.chmod(dircd_git, 0)
    try:
        got = jev.named(r_open_dircd, reg=reg_tw4)
        check(got.unknown and got.keys == (), "mode-0000 .git dir must fail closed: %r" % (got,))
    finally:
        os.chmod(dircd_git, 0o755)
    os.chmod(ptr_file, 0)
    try:
        got = jev.named(r_open_symfile, reg=reg_tw4)
        check(got.unknown and got.keys == (), "mode-0000 .git symlink target file must fail closed: %r" % (got,))
    finally:
        os.chmod(ptr_file, 0o644)

# in-checkout non-.git/.bare gitdir/commondir targets and bare-PROJECTS _main_of (R2)
r_open_dircd_in = os.path.join(P, "open-dircd-in")
os.makedirs(os.path.join(r_open_dircd_in, ".git"))
wfile(os.path.join(r_open_dircd_in, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_dircd_in, ".git", "commondir"), "../nested/bare.git\n")
r_dircd_in_nested = mkrepo(os.path.join(r_open_dircd_in, "nested"))
git("clone", "-q", "--bare", r_open, os.path.join(r_dircd_in_nested, "bare.git"))
r_dircd_in_sub = os.path.join(r_open_dircd_in, "sub")
os.makedirs(r_dircd_in_sub)
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_open_dircd_in, "to-open.json"))
r_open_notes_in = os.path.join(P, "open-notes-in")
os.makedirs(os.path.join(r_open_notes_in, ".git"))
wfile(os.path.join(r_open_notes_in, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_notes_in, ".git", "commondir"), "../notes/bare.git\n")
git("clone", "-q", "--bare", r_open, os.path.join(r_open_notes_in, "notes", "bare.git"))
r_open_priv = os.path.join(P, "open-priv")
os.makedirs(os.path.join(r_open_priv, ".git"))
wfile(os.path.join(r_open_priv, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_priv, ".git", "commondir"), "../privdir/bare.git\n")
git("clone", "-q", "--bare", r_open, os.path.join(r_open_priv, "privdir", "bare.git"))
os.symlink(os.path.join(r_open_priv, "privdir"), os.path.join(P, "privkey-in"))
cd_in = wfile(os.path.join(T, "cd-in"), "../nested/bare.git\n")
r_open_symcd_in = os.path.join(P, "open-symcd-in")
os.makedirs(os.path.join(r_open_symcd_in, "fake-wt"))
wfile(os.path.join(r_open_symcd_in, ".git"), "gitdir: ./fake-wt\n")
wfile(os.path.join(r_open_symcd_in, "fake-wt", "HEAD"), "ref: refs/heads/main\n")
os.symlink(cd_in, os.path.join(r_open_symcd_in, "fake-wt", "commondir"))
r_symcd_in_nested = mkrepo(os.path.join(r_open_symcd_in, "nested"))
git("clone", "-q", "--bare", r_open, os.path.join(r_symcd_in_nested, "bare.git"))
gf_in = wfile(os.path.join(T, "gf-in"), "gitdir: ./nested/bare.git\n")
r_open_symfile_in = os.path.join(P, "open-symfile-in")
os.makedirs(r_open_symfile_in)
os.symlink(gf_in, os.path.join(r_open_symfile_in, ".git"))
r_symfile_in_nested = mkrepo(os.path.join(r_open_symfile_in, "nested"))
git("clone", "-q", "--bare", r_open, os.path.join(r_symfile_in_nested, "bare.git"))
reg_tw5 = {"repos": dict(reg_tw4["repos"], **{
    "open-dircd-in": {}, "open-dircd-in/nested": {}, "open-notes-in": {}, "open-priv": {},
    "privkey-in": {}, "open-symcd-in": {}, "open-symcd-in/nested": {},
    "open-symfile-in": {}, "open-symfile-in/nested": {},
})}
expect("open-dircd-in", r_open_dircd_in, "open-dircd-in", ("open-dircd-in",),
       ("open-dircd-in/nested", "nested", "open-dircd-in"), reg=reg_tw5)
for pp in (r_dircd_in_sub, os.path.join(r_open_dircd_in, "to-open.json"),
           os.path.join(r_open_dircd_in, "gone.json")):
    has(pp, "open-dircd-in/nested", "nested", reg=reg_tw5)
expect("open-notes-in", r_open_notes_in, "open-notes-in", ("open-notes-in",),
       ("open-notes-in/notes", "open-notes-in/notes/bare.git", "open-notes-in"), reg=reg_tw5)
expect("open-priv", r_open_priv, "open-priv", ("open-priv",),
       ("privkey-in", "privdir", "open-priv/privdir", "open-priv"), reg=reg_tw5)
expect("open-symcd-in", r_open_symcd_in, "open-symcd-in", ("open-symcd-in",),
       ("open-symcd-in/nested", "nested", "open-symcd-in"), ("fake-wt",), reg=reg_tw5)
expect("open-symfile-in", r_open_symfile_in, "open-symfile-in", ("open-symfile-in",),
       ("open-symfile-in/nested", "nested", "open-symfile-in"), ("gf-in",), reg=reg_tw5)
lacks(r_open_self_sym, "my-gitfile", reg=reg_tw4)
if os.geteuid() != 0:
    dircd_in_ngit = os.path.join(r_dircd_in_nested, ".git")
    os.chmod(dircd_in_ngit, 0)
    try:
        for pp in (r_open_dircd_in, r_dircd_in_sub, os.path.join(r_open_dircd_in, "to-open.json"),
                   os.path.join(r_open_dircd_in, "gone.json")):
            got = jev.named(pp, reg=reg_tw5)
            check(got.unknown and got.keys == (),
                  "mode-0000 nested/.git on open-dircd-in %s must fail closed: %r" % (pp, got))
    finally:
        os.chmod(dircd_in_ngit, 0o755)
p2 = os.path.join(T, "bare-proj")
git("clone", "-q", "--bare", r_open, p2)
os.symlink(p2, os.path.join(p2, "allp"))
r_p2_cs = os.path.join(p2, "client", "s")
os.makedirs(r_p2_cs)
wfile(os.path.join(r_p2_cs, ".git"), "gitdir: %s\n" % p2)
r_p2_wt_out = os.path.join(T, "bare-proj-wt-out")
git("-C", p2, "worktree", "add", "-q", r_p2_wt_out, "-b", "wt-bp-out")
r_p2_wt_in = os.path.join(p2, "wt-in")
git("-C", p2, "worktree", "add", "-q", r_p2_wt_in, "-b", "wt-bp-in")
jev.common.PROJECTS = Path(p2)
try:
    for reg_bp in ({"repos": {"allp": {}, "client/s": {}}}, {"repos": {p2: {}, "client/s": {}}}):
        for tag, pp in (("bare-proj-wt-out", r_p2_wt_out), ("bare-proj-wt-in", r_p2_wt_in)):
            got = expect(tag, pp, "client/s", ("client/s",), ("client/s", "s"),
                         ("allp", p2, "bare-proj"), reg=reg_bp)
            check(got.checkout == r_p2_cs, "%s checkout must be client/s: %r" % (tag, got))
    for reg_bp in ({"repos": {"allp": {}}}, {"repos": {p2: {}}}, {"repos": {}}):
        got_in = expect("bare-proj-wt-in-unowned", r_p2_wt_in, "wt-in", (), ("wt-in",),
                        ("allp", p2, "bare-proj"), reg=reg_bp)
        check(got_in.checkout == r_p2_wt_in, "wt-in checkout must be itself: %r" % (got_in,))
        got_out = expect("bare-proj-wt-out-unowned", r_p2_wt_out, "bare-proj-wt-out", (), ("bare-proj-wt-out",),
                         ("allp", p2, "bare-proj"), reg=reg_bp)
        check(got_out.checkout == r_p2_wt_out, "wt-out checkout must be itself: %r" % (got_out,))
finally:
    jev.common.PROJECTS = Path(P)

# _store_owners commondir/symlinked-gitfile owners, parent-dir EACCES, direct store queries,
# bare gitdirs with commondir, self-referencing commondir, outside ext parent, and APFS _main_of
st_d = os.path.join(T, "st-d.git")
git("clone", "-q", "--bare", r_open, st_d)
r_dircd_own = os.path.join(P, "client", "dircd-own")
os.makedirs(os.path.join(r_dircd_own, ".git"))
wfile(os.path.join(r_dircd_own, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_dircd_own, ".git", "commondir"), st_d + "\n")
r_wt_d = os.path.join(T, "wt-d")
git("-C", r_dircd_own, "worktree", "add", "-q", r_wt_d, "-b", "wt-d")
r_open_dc_share = os.path.join(P, "open-dc-share")
os.makedirs(r_open_dc_share)
wfile(os.path.join(r_open_dc_share, ".git"), "gitdir: %s\n" % st_d)
st_f = os.path.join(T, "st-f.git")
git("clone", "-q", "--bare", r_open, st_f)
r_fakewt_own = os.path.join(P, "client", "fakewt-own")
os.makedirs(os.path.join(r_fakewt_own, "fake-wt"))
wfile(os.path.join(r_fakewt_own, ".git"), "gitdir: ./fake-wt\n")
wfile(os.path.join(r_fakewt_own, "fake-wt", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_fakewt_own, "fake-wt", "commondir"), st_f + "\n")
r_wt_f = os.path.join(T, "wt-f")
git("-C", r_fakewt_own, "worktree", "add", "-q", r_wt_f, "-b", "wt-f")
st_s = os.path.join(T, "st-s.git")
git("clone", "-q", "--bare", r_open, st_s)
r_selfsym_own = os.path.join(P, "client", "selfsym-own")
os.makedirs(r_selfsym_own)
wfile(os.path.join(r_selfsym_own, "my-gf"), "gitdir: %s\n" % st_s)
os.symlink("./my-gf", os.path.join(r_selfsym_own, ".git"))
r_wt_s = os.path.join(T, "wt-s")
git("-C", r_selfsym_own, "worktree", "add", "-q", r_wt_s, "-b", "wt-s")
r_open_sym_share = os.path.join(P, "open-sym-share")
os.makedirs(r_open_sym_share)
wfile(os.path.join(r_open_sym_share, ".git"), "gitdir: %s\n" % st_s)
reg_own = {"repos": dict(REG["repos"], **{
    "client/dircd-own": {}, "client/fakewt-own": {}, "client/selfsym-own": {},
})}
expect("wt-d", r_wt_d, "client/dircd-own", ("client/dircd-own",), ("client/dircd-own", "dircd-own"), reg=reg_own)
expect("wt-f", r_wt_f, "client/fakewt-own", ("client/fakewt-own",), ("client/fakewt-own", "fakewt-own"), reg=reg_own)
expect("wt-s", r_wt_s, "client/selfsym-own", ("client/selfsym-own",), ("client/selfsym-own", "selfsym-own"), reg=reg_own)
reg_own_sh = {"repos": dict(reg_own["repos"], **{"open-dc-share": {}, "open-sym-share": {}})}
expect("wt-d-shared", r_wt_d, "client/dircd-own", ("client/dircd-own",),
       ("client/dircd-own", "dircd-own", "open-dc-share"), reg=reg_own_sh)
expect("wt-s-shared", r_wt_s, "client/selfsym-own", ("client/selfsym-own",),
       ("client/selfsym-own", "selfsym-own", "open-sym-share"), reg=reg_own_sh)
has(r_open_dc_share, "client/dircd-own", "dircd-own", "open-dc-share", reg=reg_own_sh)
has(r_open_sym_share, "client/selfsym-own", "selfsym-own", "open-sym-share", reg=reg_own_sh)
if os.geteuid() != 0:
    hid_parent = os.path.join(P, "hid-parent")
    r_hid2 = os.path.join(hid_parent, "hid2")
    st_hid2 = os.path.join(T, "st-hid2.git")
    git("init", "-q", "--separate-git-dir", st_hid2, r_hid2)
    git("-C", r_hid2, "commit", "-q", "--allow-empty", "-m", "hid2")
    r_wt_hid2 = os.path.join(T, "wt-hid2")
    git("-C", r_hid2, "worktree", "add", "-q", r_wt_hid2, "-b", "wt-hid2")
    reg_hid2 = {"repos": {"hid-parent/hid2": {}}}
    expect("wt-hid2-ok", r_wt_hid2, "hid-parent/hid2", ("hid-parent/hid2",), ("hid-parent/hid2", "hid2"), reg=reg_hid2)
    os.chmod(hid_parent, 0)
    try:
        got = jev.named(r_wt_hid2, reg=reg_hid2)
        check(got.unknown and got.keys == (), "mode-0000 owner parent dir must fail closed: %r" % (got,))
    finally:
        os.chmod(hid_parent, 0o755)
# direct queries on store folders and shared .git directories
r_box = os.path.join(P, "stores", "box")
r_secret_s5 = os.path.join(P, "client", "secret-s5")
os.makedirs(r_box)
git("init", "-q", "--separate-git-dir", os.path.join(r_box, ".git"), r_secret_s5)
git("-C", r_secret_s5, "commit", "-q", "--allow-empty", "-m", "s5")
has(r_box, "client/secret-s5", "secret-s5", "stores/box", reg={"repos": {"client/secret-s5": {}}})
r_client_twin_o = os.path.join(P, "client", "twin-open")
os.makedirs(r_client_twin_o)
wfile(os.path.join(r_client_twin_o, ".git"), "gitdir: %s\n" % os.path.join(r_open, ".git"))
has(r_open, "open", "client/twin-open", "twin-open", reg={"repos": {"open": {}, "client/twin-open": {}}})
# bare gitdirs (nested, top-level, outside, minimal HEAD+commondir) and unreadable/looping commondir
r_bare_in = os.path.join(r_open, "bare-in")
git("clone", "-q", "--bare", r_open, r_bare_in)
wfile(os.path.join(r_bare_in, "commondir"), os.path.join(r_client_secret, ".git") + "\n")
os.makedirs(os.path.join(r_bare_in, "deep"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(r_bare_in, "to-open.json"))
r_my_bare = os.path.join(r_open, "my-bare.git")
git("clone", "-q", "--bare", r_open, r_my_bare)
r_open_bare_cd = os.path.join(P, "open-bare.git")
git("clone", "-q", "--bare", r_open, r_open_bare_cd)
wfile(os.path.join(r_open_bare_cd, "commondir"), os.path.join(r_client_secret, ".git") + "\n")
r_loop_bare = os.path.join(P, "loop-bare.git")
git("clone", "-q", "--bare", r_open, r_loop_bare)
os.symlink(loop_a, os.path.join(r_loop_bare, "commondir"))
r_min_bare = os.path.join(P, "min-bare")
os.makedirs(r_min_bare)
wfile(os.path.join(r_min_bare, "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_min_bare, "commondir"), os.path.join(r_client_secret, ".git") + "\n")
r_out_bare_cd = os.path.join(T, "out-bare.git")
git("clone", "-q", "--bare", r_open, r_out_bare_cd)
wfile(os.path.join(r_out_bare_cd, "commondir"), os.path.join(r_client_secret, ".git") + "\n")
try:
    for tag, pp in (("bare-in", r_bare_in), ("bare-in-deep", os.path.join(r_bare_in, "deep"))):
        got = expect(tag, pp, "open/bare-in", (), ("client/secret", "secret", "open", "open/bare-in"))
        check(got.checkout == r_bare_in, "%s checkout must be bare-in: %r" % (tag, got))
    for pp in (os.path.join(r_bare_in, "to-open.json"), os.path.join(r_bare_in, "gone.json")):
        has(pp, "client/secret", "secret", "open")
    got_mb = expect("my-bare-nested", r_my_bare, "open/my-bare.git", (), ("open", "open/my-bare.git"))
    check(got_mb.checkout == r_my_bare, "nested bare clone must not register under open: %r" % (got_mb,))
    for tag, pp in (("open-bare", r_open_bare_cd), ("open-bare-refs", os.path.join(r_open_bare_cd, "refs"))):
        expect(tag, pp, "open-bare.git", (), ("client/secret", "secret", "open-bare.git"))
    expect("min-bare", r_min_bare, "min-bare", (), ("client/secret", "secret", "min-bare"))
    expect("out-bare-cd", r_out_bare_cd, "out-bare.git", (), ("client/secret", "secret", "out-bare.git"))
    expect("loop-bare", r_loop_bare, None, (), unknown=True)
    expect("bare-dotbare-refs", os.path.join(r_bare, ".bare", "refs"), "bare", ("bare",), ("bare",))
    if os.geteuid() != 0:
        for cd_p, targets in (
            (os.path.join(r_bare_in, "commondir"),
             (r_bare_in, os.path.join(r_bare_in, "deep"),
              os.path.join(r_bare_in, "to-open.json"), os.path.join(r_bare_in, "gone.json"))),
            (os.path.join(r_open_bare_cd, "commondir"),
             (r_open_bare_cd, os.path.join(r_open_bare_cd, "refs"))),
        ):
            os.chmod(cd_p, 0)
            try:
                for pp in targets:
                    got = jev.named(pp, reg=REG)
                    check(got.unknown and got.keys == (), "mode-0000 bare commondir %s must fail closed: %r" % (pp, got))
            finally:
                os.chmod(cd_p, 0o644)
finally:
    shutil.rmtree(r_bare_in)
    shutil.rmtree(r_my_bare)
# self-referencing commondir and outside non-.git/.bare store parent folder
r_open_notes_sc = os.path.join(P, "open-notes-selfcd")
os.makedirs(r_open_notes_sc)
git("clone", "-q", "--bare", r_open, os.path.join(r_open_notes_sc, "notes", "bare.git"))
wfile(os.path.join(r_open_notes_sc, ".git"), "gitdir: ./notes/bare.git\n")
wfile(os.path.join(r_open_notes_sc, "notes", "bare.git", "commondir"), ".\n")
r_client_ub = os.path.join(P, "client", "unlisted-bare.git")
git("clone", "-q", "--bare", r_open, r_client_ub)
wfile(os.path.join(r_client_ub, "commondir"), ".\n")
r_open_selfcd = os.path.join(P, "open-selfcd")
os.makedirs(r_open_selfcd)
wfile(os.path.join(r_open_selfcd, ".git"), "gitdir: ../client/unlisted-bare.git\n")
r_notes_bare = os.path.join(P, "notes", "bare.git")
git("clone", "-q", "--bare", r_open, r_notes_bare)
r_open_no1 = os.path.join(P, "open-notes-out1")
os.makedirs(os.path.join(r_open_no1, ".git"))
wfile(os.path.join(r_open_no1, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_no1, ".git", "commondir"), "../../notes/bare.git\n")
r_open_nogd = os.path.join(P, "open-notes-out-gd")
os.makedirs(r_open_nogd)
wfile(os.path.join(r_open_nogd, ".git"), "gitdir: ../notes/bare.git\n")
r_out_notes_bare = os.path.join(T, "out", "notes", "bare.git")
git("clone", "-q", "--bare", r_open, r_out_notes_bare)
r_open_no2 = os.path.join(P, "open-notes-out2")
os.makedirs(os.path.join(r_open_no2, ".git"))
wfile(os.path.join(r_open_no2, ".git", "HEAD"), "ref: refs/heads/main\n")
wfile(os.path.join(r_open_no2, ".git", "commondir"), r_out_notes_bare + "\n")
reg_sc = {"repos": dict(REG["repos"], **{
    "open-notes-selfcd": {}, "open-selfcd": {},
    "open-notes-out1": {}, "open-notes-out-gd": {}, "open-notes-out2": {},
})}
try:
    expect("open-notes-selfcd", r_open_notes_sc, "open-notes-selfcd", ("open-notes-selfcd",),
           ("open-notes-selfcd/notes", "open-notes-selfcd/notes/bare.git", "open-notes-selfcd"), reg=reg_sc)
    expect("open-selfcd", r_open_selfcd, "open-selfcd", ("open-selfcd",),
           ("client/unlisted-bare.git", "open-selfcd"), reg=reg_sc)
    expect("open-notes-out1", r_open_no1, "open-notes-out1", ("open-notes-out1",),
           ("notes", "notes/bare.git", "open-notes-out1"), reg=reg_sc)
    expect("open-notes-out-gd", r_open_nogd, "open-notes-out-gd", ("open-notes-out-gd",),
           ("notes", "notes/bare.git", "open-notes-out-gd"), reg=reg_sc)
    expect("open-notes-out2", r_open_no2, "open-notes-out2", ("open-notes-out2",),
           (os.path.join(T, "out", "notes"), r_out_notes_bare, "open-notes-out2"), reg=reg_sc)
finally:
    shutil.rmtree(r_notes_bare)
# APFS case-mismatched bare and empty-checkout ownership in _main_of must not be hijacked by an open .git link
r_empty_demo = mkrepo(os.path.join(T, "elsewhere", "empty-demo"))
os.symlink(r_empty_demo, os.path.join(P, "org-empty-demo"))
r_gitlink_ed = os.path.join(P, "gitlink-ed")
os.makedirs(r_gitlink_ed)
os.symlink(os.path.join(r_empty_demo, ".git"), os.path.join(r_gitlink_ed, ".git"))
reg_apfs_own = {r_abs_bare: {}, "gitlink-ab": {}, "org-empty-demo": {}, "gitlink-ed": {}}
ab_up = os.path.join(T, "ABS-BARE.GIT")
ed_up = os.path.join(T, "ELSEWHERE", "EMPTY-DEMO")
ed_up_git = os.path.join(ed_up, ".git")
if os.path.exists(ab_up):
    check(jev._main_of(ab_up, reg_apfs_own, P) == (ab_up, False),
          "APFS bare _main_of hijacked: %r" % (jev._main_of(ab_up, reg_apfs_own, P),))
    check(jev._main_of(ed_up_git, reg_apfs_own, P) == (ed_up, False),
          "APFS empty checkout _main_of hijacked: %r" % (jev._main_of(ed_up_git, reg_apfs_own, P),))
else:
    real_sf, real_ld = jev._same_file, jev.os.listdir
    ci_map = {ab_up: r_abs_bare, ed_up: r_empty_demo, ed_up_git: os.path.join(r_empty_demo, ".git")}
    class _CiListdir:
        def __call__(self, p): return real_ld(ci_map.get(p, p))
    jev._same_file = lambda a, b, nlink1=False: real_sf(ci_map.get(a, a), ci_map.get(b, b), nlink1=nlink1)
    jev.os.listdir = _CiListdir()
    try:
        check(jev._main_of(ab_up, reg_apfs_own, P) == (ab_up, False),
              "case-mismatched bare _main_of hijacked: %r" % (jev._main_of(ab_up, reg_apfs_own, P),))
        check(jev._main_of(ed_up_git, reg_apfs_own, P) == (ed_up, False),
              "case-mismatched empty checkout _main_of hijacked: %r" % (jev._main_of(ed_up_git, reg_apfs_own, P),))
    finally:
        jev._same_file, jev.os.listdir = real_sf, real_ld

# ---- a store's own folders, an owner's odd layouts, a git dir on a mount, a cwd in a bare repo -----------
r_adm = mkrepo(os.path.join(P, "adm"))
git("-C", r_adm, "worktree", "add", "-q", os.path.join(T, "adm-wt"), "-b", "adm-wt")
git("-C", r_adm, "submodule", "-q", "add", r_sub_src, "vendor/sub")
git("-C", os.path.join(r_adm, "vendor", "sub"), "worktree", "add", "-q", os.path.join(T, "adm-subwt"), "-b", "subwt")
reg_adm = {"repos": dict(REG["repos"], **{"adm": {}, "lay2": {}, "layrepo.git": {}, "topbare.git": {}})}
adm_brief = wfile(os.path.join(r_adm, ".git", "worktrees", "adm-wt", "claude", "brief.md"))
for tag, pp in (("adm-wt-dir", adm_brief), ("adm-mod", os.path.join(r_adm, ".git", "modules", "vendor", "sub", "HEAD"))):
    got = expect(tag, pp, "adm", ("adm",), ("adm",), reg=reg_adm)
    check(got.checkout == r_adm, "%s checkout must be adm: %r" % (tag, got))
for lay, store in (("lay2", ".bare"), ("layrepo.git", "repo.git")):
    lp = os.path.join(P, lay)
    git("clone", "-q", "--bare", r_sub_src, os.path.join(lp, store))
    wfile(os.path.join(lp, ".git"), "gitdir: ./%s\n" % store)
    git("-C", lp, "worktree", "add", "-q", os.path.join(lp, "tree"), "-b", "tree")
    for pp in (lp, os.path.join(lp, "tree"), os.path.join(lp, store, "HEAD"), os.path.join(lp, store, "worktrees", "tree", "HEAD")):
        expect("owned-store " + os.path.relpath(pp, P), pp, lay, (lay,), (lay,), reg=reg_adm)
reg_sub = {"repos": dict(REG["repos"], **{"adm": {}, "adm/vendor/sub": {}})}
adm_mod = os.path.join(r_adm, ".git", "modules", "vendor", "sub")
adm_mod_brief = wfile(os.path.join(adm_mod, "worktrees", "adm-subwt", "claude", "brief.md"))
sub_paths = (("sub-wt", os.path.join(T, "adm-subwt")), ("sub-mod", os.path.join(adm_mod, "HEAD")), ("sub-mod-wt", adm_mod_brief))
for tag, pp in sub_paths:
    expect(tag, pp, "adm/vendor/sub", ("adm/vendor/sub",), ("adm", "adm/vendor/sub", "sub"), reg=reg_sub)
got_gone = jev.named(os.path.join(adm_mod, "gone.md"), reg=reg_sub)
check({"adm/vendor/sub", "sub"} <= set(got_gone.names), "a missing file in a submodule's git dir lost its names: %r" % (got_gone,))
sub_git = os.path.join(r_adm, "vendor", "sub", ".git")
os.chmod(sub_git, 0)
try:
    if not os.access(sub_git, os.R_OK):
        for tag, pp in sub_paths:
            check(jev.named(pp, reg=reg_sub).unknown, "%s must be unknown where the submodule's .git does not read" % tag)
finally:
    os.chmod(sub_git, 0o644)
# A registered folder that is itself a linked worktree: a name of its store's other checkouts, never their owner
r_pub = mkrepo(os.path.join(P, "pub2"))
r_pub_site = os.path.join(P, "client", "site2")
git("-C", r_pub, "worktree", "add", "-q", r_pub_site, "-b", "site2")
git("-C", r_pub, "worktree", "add", "-q", os.path.join(T, "pub2-wt"), "-b", "pub2-wt")
reg_pub = {"repos": dict(REG["repos"], **{"pub2": {}, "client/site2": {}})}
site_admin = wfile(os.path.join(r_pub, ".git", "worktrees", "site2", "claude", "b.md"))
for pp in (r_pub, os.path.join(T, "pub2-wt"), site_admin):
    expect("wt-key " + os.path.basename(pp), pp, "pub2", ("pub2",), ("pub2", "client/site2", "site2"), reg=reg_pub)
# The store folder moved and a link left in its place: git still reads the owner's .git, so the owner is found
r_moved, gits = os.path.join(P, "client", "moved"), os.path.join(H, "gits")
os.makedirs(gits)
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(gits, "moved.git"), r_moved)
git("-C", r_moved, "commit", "-q", "--allow-empty", "-m", "init")
os.makedirs(os.path.join(T, "disk2"))
os.rename(gits, os.path.join(T, "disk2", "gits"))
os.symlink(os.path.join(T, "disk2", "gits"), gits)
git("-C", r_moved, "worktree", "add", "-q", os.path.join(T, "moved-wt"), "-b", "moved-wt")
reg_moved = {"repos": dict(REG["repos"], **{"client/moved": {}})}
expect("moved-store-wt", os.path.join(T, "moved-wt"), "client/moved", ("client/moved",), ("client/moved", "moved"), reg=reg_moved)
# the same with the store two folders below PROJECTS, where the link is off both the store's path and the owner's
r_deep, deep_gits = os.path.join(P, "client", "deepst"), os.path.join(P, "stores3", "in", "gits")
os.makedirs(deep_gits)
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(deep_gits, "deepst.git"), r_deep)
git("-C", r_deep, "commit", "-q", "--allow-empty", "-m", "init")
os.rename(deep_gits, os.path.join(T, "disk2", "deep-gits"))
os.symlink(os.path.join(T, "disk2", "deep-gits"), deep_gits)
git("-C", r_deep, "worktree", "add", "-q", os.path.join(T, "deepst-wt"), "-b", "deepst-wt")
reg_deep = {"repos": dict(REG["repos"], **{"client/deepst": {}})}
expect("deep-store-wt", os.path.join(T, "deepst-wt"), "client/deepst", ("client/deepst",), ("client/deepst", "deepst"), reg=reg_deep)
# A store under PROJECTS whose registered owner's .git does not read: its worktree is unknown, as for one outside
r_psep, psep_git = os.path.join(P, "client", "psep"), os.path.join(P, "client", "psep", ".git")
os.makedirs(os.path.join(P, "stores2"))
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(P, "stores2", "psep.git"), r_psep)
git("-C", r_psep, "commit", "-q", "--allow-empty", "-m", "init")
git("-C", r_psep, "worktree", "add", "-q", os.path.join(T, "psep-wt"), "-b", "psep-wt")
reg_psep = {"repos": dict(REG["repos"], **{"client/psep": {}})}
check({"client/psep", "psep"} <= set(jev.named(os.path.join(T, "psep-wt"), reg=reg_psep).names), "psep-wt lost its owner's names")
os.chmod(psep_git, 0)
try:
    if not os.access(psep_git, os.R_OK):
        check(jev.named(os.path.join(T, "psep-wt"), reg=reg_psep).unknown, "psep-wt must be unknown where its owner's .git does not read")
finally:
    os.chmod(psep_git, 0o644)
# .. after a link to PROJECTS folds to PROJECTS for main, which refuses it (R10); the home folder itself stays known
os.symlink(P, os.path.join(P, "self"))
try:
    check(jev.named(os.path.join(P, "self", ".."), reg=REG).unknown, "<P>/self/.. must be unknown")
    check(not jev.named(H, reg=REG).unknown, "the home folder stays known")
finally:
    os.unlink(os.path.join(P, "self"))
# A link to a file inside a checkout lends no bare name of the group folder above that checkout
os.symlink(os.path.join(r_unlisted, "zz"), os.path.join(r_app, "lk"))
wfile(os.path.join(r_unlisted, "zz"))
got_lk = jev.named(os.path.join(r_app, "lk"), reg=REG)
check("org/app" in got_lk.names and "org" not in got_lk.names, "file link in a checkout names its group: %r" % (got_lk,))
# PROJECTS' own .git names nothing, so it does not take a bare repo directly below from its key (R2)
r_topbare = os.path.join(P, "topbare.git")
git("clone", "-q", "--bare", r_sub_src, r_topbare)
wfile(os.path.join(P, ".git"), "gitdir: ./topbare.git\n")
try:
    expect("topbare", os.path.join(r_topbare, "HEAD"), "topbare.git", ("topbare.git",), ("topbare.git",), reg=reg_adm)
finally:
    os.unlink(os.path.join(P, ".git"))
# A registered repo with its git dir on a mount: no other checkout's name looks below that mount (R4)
nas = os.path.join(T, "mnt", "nas")
os.makedirs(os.path.join(nas, "gits", "far.git"))
wfile(os.path.join(P, "farf", ".git"), "gitdir: %s\n" % os.path.join(nas, "gits", "far.git"))
os.makedirs(os.path.join(P, "farl"))
os.symlink(os.path.join(nas, "gits", "far.git"), os.path.join(P, "farl", ".git"))
rel_far = os.path.relpath(os.path.join(nas, "gits", "far.git"), os.path.join(P, "relf"))
wfile(os.path.join(P, "relf", ".git"), "gitdir: %s\n" % rel_far)
os.makedirs(os.path.join(P, "rell"))
os.symlink(rel_far, os.path.join(P, "rell", ".git"))
os.makedirs(os.path.join(P, "stores4", "in"))
os.symlink(os.path.join(nas, "gits"), os.path.join(P, "stores4", "in", "gits"))
wfile(os.path.join(P, "farp", ".git"), "gitdir: %s\n" % os.path.join(P, "stores4", "in", "gits", "far.git"))
os.symlink(nas, os.path.join(P, "s16-nas-key"))
reg_nas = {"repos": dict(REG["repos"], farf={}, farl={}, relf={}, rell={}, farp={},
                         **{"s16-nas-key": {}, "s16-nas-key/repo": {}})}
looked, real_calls = [], {n: getattr(os, n) for n in ("stat", "lstat", "readlink", "listdir")}


def spied(fn):
    def call(p, *a, **kw):
        if isinstance(p, (str, os.PathLike)) and (os.fspath(p) + "/").startswith(nas + "/"):
            looked.append(os.fspath(p))
        return fn(p, *a, **kw)
    return call


for n, fn in real_calls.items():
    setattr(os, n, spied(fn))
try:
    for pp in (r_open, r_unlisted, os.path.join(r_open, "none.json"), r_open_wt_out):
        jev.named(pp, reg=reg_nas)
    check(not looked, "naming another checkout looked below a mount: %r" % (looked[:4],))
    jev.named(os.path.join(P, "farf"), reg=reg_nas)
    check(looked, "the mount spy saw nothing, even for the checkout whose git dir is there")
finally:
    for n, fn in real_calls.items():
        setattr(os, n, fn)
# A cwd main's repo_of cannot name is unknown, as main refuses it (R10): inside a bare repo or a store too
r_mirror = os.path.join(T, "backup", "mirror.git")
git("clone", "-q", "--bare", r_client_secret, r_mirror)
for pp in (r_mirror, os.path.join(r_mirror, "refs"), r_topbare, os.path.join(P, "newthing")):
    check(jev.named(pp, reg=REG, from_cwd=True).unknown, "cwd without a checkout must be unknown: " + pp)
    check(not jev.named(pp, reg=REG).unknown, "the same path given as a source is known: " + pp)
check(jev.named(os.path.join(r_open, "sub"), reg=REG, from_cwd=True).keys == ("open",), "a cwd in a checkout keeps its key")

# ---- a store far off behind a link, logs folders, a repo kept in a folder called worktrees, PROJECTS moved ----
# A relative .git through a link two parts off every path the walk may take: the owner is not read, so unknown
r_rel, rel_in = os.path.join(P, "client", "relst"), os.path.join(H, "data2", "in")
os.makedirs(rel_in)
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(rel_in, "relst.git"), r_rel)
git("-C", r_rel, "commit", "-q", "--allow-empty", "-m", "init")
wfile(os.path.join(r_rel, ".git"), "gitdir: ../../../data2/in/relst.git\n")
r_supf, sup_gits = os.path.join(P, "supf"), os.path.join(H, "data3", "gits")
os.makedirs(sup_gits)
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(sup_gits, "supf.git"), r_supf)
git("-C", r_supf, "commit", "-q", "--allow-empty", "-m", "init")
git("-C", r_supf, "submodule", "-q", "add", r_sub_src, "vendor/sub")
git("-C", os.path.join(r_supf, "vendor", "sub"), "worktree", "add", "-q", os.path.join(T, "supf-subwt"), "-b", "supf-subwt")
for old_dir, new_dir in ((rel_in, os.path.join(T, "disk2", "rel-in")), (sup_gits, os.path.join(T, "disk2", "sup-gits"))):
    os.rename(old_dir, new_dir)
    os.symlink(new_dir, old_dir)
git("-C", r_rel, "worktree", "add", "-q", os.path.join(T, "relst-wt"), "-b", "relst-wt")
reg_far = {"repos": dict(REG["repos"], **{"client/relst": {}, "supf/vendor/sub": {}})}
for pp in (os.path.join(T, "relst-wt"), os.path.join(T, "supf-subwt"), os.path.join(T, "supf-subwt", "gone.md")):
    check(jev.named(pp, reg=reg_far).unknown, "an owner whose store cannot be followed must leave its worktree unknown: " + pp)
expect("far-other-wt", os.path.join(T, "moved-wt"), "client/moved", ("client/moved",), ("client/moved",),
       reg={"repos": dict(reg_far["repos"], **{"client/moved": {}})})
# a store no key names stays known beside one that cannot be followed, and so does a registered worktree called as its store
mkrepo(os.path.join(T, "srv-seed"))
for name, reg_n in (("zz.git", reg_far), ("samesite", {"repos": dict(REG["repos"], **{"samesite": {}})})):
    bare, wt1, wt2 = os.path.join(T, "srv", name), os.path.join(P, "samesite" if name == "samesite" else "zz"), os.path.join(T, "wt2-" + name)
    git("clone", "-q", "--bare", os.path.join(T, "srv-seed"), bare)
    git("-C", bare, "worktree", "add", "-q", "-b", "one", wt1)
    git("-C", bare, "worktree", "add", "-q", "-b", "two", wt2)
    for pp in (wt1, os.path.join(wt1, "gone.md"), wt2):
        got = jev.named(pp, reg=reg_n)
        check(not got.unknown, "a worktree whose store is no unread owner's must stay known: %s: %r" % (pp, got))
        check(name != "samesite" or "samesite" in got.names, "a registered worktree called as its store loses its name: %s: %r" % (pp, got))
# .git/logs and .git/refs/remotes/<name> hold a HEAD and are no git dir: an unrelated folder's unread .git is not theirs
logs = [os.path.join(r_open, ".git", "logs", "HEAD"), os.path.join(r_open, ".git", "refs", "remotes", "origin", "HEAD")]
wfile(logs[1], "ref: refs/remotes/origin/main\n")
os.chmod(psep_git, 0)
try:
    if not os.access(psep_git, os.R_OK):
        for pp in logs:
            expect("logs " + os.path.basename(os.path.dirname(pp)), pp, "open", ("open",), ("open",), reg=reg_psep)
        check(not jev.named(os.path.join(r_open, ".git", "logs", "gone"), reg=reg_psep).unknown, "a missing log must stay known")
finally:
    os.chmod(psep_git, 0o644)
# A separate repo whose git dir only lies in a folder called worktrees shares nothing with the checkout around it
r_qs = os.path.join(P, "client", "qs")
os.makedirs(os.path.join(r_pub, "worktrees"))
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(r_pub, "worktrees", "q.git"), r_qs)
reg_qs = {"repos": dict(reg_pub["repos"], **{"client/qs": {}})}
expect("wt-named-folder", r_pub, "pub2", ("pub2",), ("pub2", "client/site2"), ("client/qs", "qs"), reg=reg_qs)
# main folds .. as text to PROJECTS and refuses, a dangling link before it or not (R10)
os.symlink(os.path.join(r_open, "gone", "x"), os.path.join(P, "dang-up"))
os.symlink(P, os.path.join(P, "self"))
try:
    for pp in (os.path.join(P, "dang-up", ".."), os.path.join(P, "self", "dang-up", "..", "..")):
        check(jev.named(pp, reg=REG).unknown, "a .. main folds to PROJECTS must be unknown: " + pp)
finally:
    os.unlink(os.path.join(P, "self"))
    os.unlink(os.path.join(P, "dang-up"))
# PROJECTS itself moved to another disk and a link left in its place: every .git still spells the old path
r_mv = os.path.join(P, "client", "mv")
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(P, "stores2", "mv.git"), r_mv)
git("-C", r_mv, "commit", "-q", "--allow-empty", "-m", "init")
git("-C", r_mv, "worktree", "add", "-q", os.path.join(T, "mv-wt"), "-b", "mv-wt")
reg_mv = {"repos": dict(reg_pub["repos"], **{"client/mv": {}})}
os.rename(P, os.path.join(T, "disk2", "projects"))
os.symlink(os.path.join(T, "disk2", "projects"), P)
try:
    for pp, want in ((os.path.join(T, "mv-wt"), {"client/mv", "mv"}), (r_pub, {"pub2", "client/site2"})):
        got = jev.named(pp, reg=reg_mv)
        check(not got.unknown and want <= set(got.names), "PROJECTS behind a link loses names %r: %r" % (want, got))
    got = jev.named(r_open_wt, reg=REG)
    check(not got.unknown and got.keys == () and "open" in got.names,
          "a worktree under moved PROJECTS keeps owner names even when its key is lost: %r" % (got,))
finally:
    os.unlink(P)
    os.rename(os.path.join(T, "disk2", "projects"), P)

# ---- S16: retain every forward link hop, including a hop followed by a missing suffix ----------------
for alias, target, want in (
    (os.path.join(r_open, "s16-to-sec-sub"), os.path.join(r_client_secret, "sub"), ("client/secret", "secret")),
    (os.path.join(T, "s16-short-sec-sub"), os.path.join(r_client_secret, "sub"), ("client/secret", "secret")),
    (os.path.join(r_open, "s16-to-notes-sub"), os.path.join(r_notes_real, "sub"), ("mynotes", "notes")),
    (os.path.join(r_open, "s16-to-pconf-sub"), plain_sub, ("client/plain-conf", "plain-conf")),
):
    os.makedirs(target, exist_ok=True)
    for leaf, dest in (("s16-open.json", os.path.join(r_open, "state.json")), ("s16-open-dir", r_open)):
        link = os.path.join(target, leaf)
        if not os.path.lexists(link): os.symlink(dest, link)
    os.symlink(target, alias)
    for suffix in ("s16-open.json", "s16-open-dir/missing.json"):
        has(os.path.join(alias, suffix), *want)

# A file-to-file chain and a chain whose last target dangles both keep the middle checkout.
for tag, last in (("live", os.path.join(r_open, "state.json")), ("dang", os.path.join(r_open, "gone-s16.json"))):
    mid = os.path.join(r_client_secret, "s16-%s.json" % tag)
    first = os.path.join(r_open, "s16-%s.json" % tag)
    os.symlink(last, mid)
    os.symlink(mid, first)
    has(first, "client/secret", "secret", "open")

# Absolute plain link holders remain evidence even when every checkout is elsewhere.
plain_outside = os.path.join(T, "s16-plain-outside")
os.makedirs(plain_outside)
plain_alias = os.path.join(r_open, "s16-plain-alias")
os.symlink(plain_outside, plain_alias)
for leaf, dest in (("live.json", os.path.join(r_open, "state.json")),
                   ("missing.json", os.path.join(r_open, "gone-s16.json"))):
    os.symlink(dest, os.path.join(plain_outside, leaf))
    has(os.path.join(plain_alias, leaf), plain_outside, os.path.join(plain_outside, leaf))
got = jev.named(os.path.join(plain_alias, "..", "missing-s16.json"), reg=REG)
check(plain_outside not in got.names, "a popped plain target must not become a holder: %r" % (got,))
# Git metadata follows the same rule for a plain folder holding a store link.
plain_owner = os.path.join(P, "s16-plain-owner")
plain_store = os.path.join(T, "s16-plain-store.git")
git("init", "-q", "-b", "main", "--separate-git-dir", plain_store, plain_owner)
plain_store_link = os.path.join(plain_outside, "store-link")
os.symlink(plain_store, plain_store_link)
wfile(os.path.join(plain_owner, ".git"), "gitdir: %s\n" % plain_store_link)
has(plain_owner, plain_outside, plain_store_link)

# A live local link to an absent registered child is not a peer's spelling claim.
org_link = os.path.join(P, "s16-org")
os.makedirs(os.path.join(T, "elsewhere-org"))
os.symlink(os.path.join(T, "elsewhere-org"), org_link)
expect("s16-local-link-missing", os.path.join(org_link, "app"), "s16-org/app", (),
       reg={"repos": {"s16-org/app": {}}})

# Keep the source's own relative label distinct from an outside path's basename for S5.
outside_client = os.path.join(T, "other", "client")
os.makedirs(outside_client)
got = jev.named(outside_client, reg=REG)
check(not got.under_projects and got.checkout is None, "outside client must carry no PROJECTS containment claim")
os.symlink(outside_client, os.path.join(P, "client-link"))
got = jev.named(os.path.join(P, "client-link"), reg=REG)
check(got.label == "client-link", "a plain linked folder must retain its own PROJECTS-relative label: %r" % (got,))

# Entering the folder above PROJECTS through a link retains the outside holder, for present and missing files.
os.symlink(H, os.path.join(r_notes_real, "s16-to-acct"))
for suffix in ("state.json", "missing-s16.json"):
    has(os.path.join(r_notes_real, "s16-to-acct", "projects", "open", suffix), "mynotes", "notes")

# A linked key, and a key below a linked group, can own a separate store's worktree.
for tag, key in (("alias", "s16-sep-alias"), ("group", "s16-group/sep")):
    owner = os.path.join(P, "s16-owners", tag, "sep")
    git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(T, "s16-%s.git" % tag), owner)
    git("-C", owner, "commit", "-q", "--allow-empty", "-m", "init")
    os.symlink(owner if tag == "alias" else os.path.dirname(owner), os.path.join(P, key.split("/")[0]))
    wt = os.path.join(T, "s16-%s-wt" % tag)
    git("-C", owner, "worktree", "add", "-q", wt, "-b", "s16-wt")
    expect("s16-store-" + tag, wt, key, (key,), (key,), reg={"repos": {key: {}}})

# The carry's far-store failure belongs at named(), where no real checkout surrounds the store.
rel_store = os.path.join(T, "disk2", "rel-in", "relst.git")
missing_store = os.path.join(rel_store, "missing-s16.json")
dang_store = os.path.join(r_open, "s16-dang-store.json")
os.symlink(missing_store, dang_store)
for pp in (rel_store, os.path.join(rel_store, "HEAD"), missing_store,
           os.path.join(rel_store, "missing-dir", "state.json"), dang_store):
    check(jev.named(pp, reg=reg_far).unknown,
          "a direct far-store query must retain an unresolved owner's unknown verdict: " + pp)
# A missing store path with a readable owner, or no possible owner, still has a known source.
readable_far = {"repos": {"client/relst": {}}}
saved_rel_git = Path(r_rel, ".git").read_text()
wfile(os.path.join(r_rel, ".git"), "gitdir: %s\n" % rel_store)
try:
    for pp in (missing_store, dang_store):
        got = jev.named(pp, reg=readable_far)
        check(not got.unknown and "client/relst" in got.names,
              "a readable far-store owner must name a missing source: %s: %r" % (pp, got))
        check(not jev.named(pp, reg={}).unknown, "an unowned store must stay known: " + pp)
finally:
    wfile(os.path.join(r_rel, ".git"), saved_rel_git)

# Keep the documented bounded-lookup limits explicit, beside the resolver's cases.
renamed_owner = os.path.join(P, "client", "s16-renamed")
os.symlink(rel_store, os.path.join(T, "disk2", "rel-in", "renamed.git"))
wfile(os.path.join(renamed_owner, ".git"), "gitdir: %s\n" % os.path.join(H, "data2", "in", "renamed.git"))
got = jev.named(os.path.join(T, "relst-wt"), reg={"repos": {"client/s16-renamed": {}}})
check(not got.unknown and "client/s16-renamed" not in got.names,
      "the renamed far-store limit changed: %r" % (got,))
readable_owner = os.path.join(P, "client", "s16-readable")
wfile(os.path.join(readable_owner, ".git"), "gitdir: %s\n" % rel_store)
got = jev.named(os.path.join(T, "relst-wt"), reg={"repos": {"client/relst": {}, "client/s16-readable": {}}})
check(not got.unknown and "client/s16-readable" in got.names and "client/relst" not in got.names,
      "one readable owner keeps the shared-store lookup's documented limit: %r" % (got,))
s5_git = os.path.join(r_s5, ".git")
os.chmod(s5_git, 0)
try:
    if not os.access(s5_git, os.R_OK):
        got = jev.named(r_s5_wt, reg={"repos": {"client/s5": {}}})
        check(not got.unknown and "client/s5" not in got.names,
              "the PROJECTS/stores/x/.git unread-owner limit changed: %r" % (got,))
finally:
    os.chmod(s5_git, 0o644)

# A submodule's admin folder in an agent worktree, and a deinitialised one, can only name
# the superproject without a readable registered submodule folder. Two readers choose the first key.
agent = os.path.join(r_adm, WT, "s16-sub")
git("-C", r_adm, "worktree", "add", "-q", agent, "-b", "s16-sub")
git("-C", agent, "submodule", "-q", "add", r_sub_src, "vendor/sub")
agent_sub = os.path.join(agent, "vendor", "sub")
agent_store = os.path.join(r_adm, ".git", "worktrees", "s16-sub", "modules", "vendor", "sub")
expect("s16-agent-sub-store", os.path.join(agent_store, "HEAD"), "adm", ("adm",), ("adm",), reg=reg_adm)
agent_key = "adm/%s/s16-sub/vendor/sub" % WT
expect("s16-registered-agent-sub-store", os.path.join(agent_store, "HEAD"), agent_key, (agent_key,),
       ("adm", agent_key, "sub"), reg={"repos": {"adm": {}, agent_key: {}}})
twin_sub = os.path.join(P, "client", "s16-twin-sub")
wfile(os.path.join(twin_sub, ".git"), "gitdir: %s\n" % adm_mod)
expect("s16-shared-sub-store", os.path.join(adm_mod, "HEAD"), "adm/vendor/sub", ("adm/vendor/sub",),
       ("adm/vendor/sub", "client/s16-twin-sub"), reg={"repos": {"adm/vendor/sub": {}, "client/s16-twin-sub": {}}})
git("-C", agent, "submodule", "deinit", "-q", "-f", "--", "vendor/sub")
expect("s16-deinit-sub-store", os.path.join(agent_store, "HEAD"), "adm", ("adm",), ("adm",),
       reg={"repos": {"adm": {}, agent_key: {}}})

# Boundary of the shared resolver: exactly forty links work; another link and lookup errors close it.
chain_dir = os.path.join(P, "s16-chain")
os.makedirs(chain_dir)
for i in range(41):
    os.symlink(str(i + 1) if i < 40 else f_conf_state, os.path.join(chain_dir, str(i)))
check(not jev.named(os.path.join(chain_dir, "1"), reg=REG).unknown, "a forty-link chain must resolve")
check(jev.named(os.path.join(chain_dir, "0"), reg=REG).unknown, "a forty-one-link chain must fail closed")
real_lstat = os.lstat


def unread_hop(path, *args, **kwargs):
    if path == os.path.join(r_client_secret, "s16-live.json"):
        raise PermissionError(13, "unreadable intermediate hop", path)
    return real_lstat(path, *args, **kwargs)


os.lstat = unread_hop
try:
    check(jev.named(os.path.join(r_open, "s16-live.json"), reg=REG).unknown,
          "an unreadable intermediate symlink hop must fail closed")
finally:
    os.lstat = real_lstat

# A grouping alias on the way to a descendant checkout is no bare repo name.
group = os.path.join(T, "s16-linked-group")
group_app = mkrepo(os.path.join(group, "app"))
wfile(os.path.join(group_app, "state.json"))
saved_org = os.path.join(T, "s16-saved-org")
org_alias = os.path.join(P, "org")
group_reg = {"repos": {"org/app": {}, "open": {}}}
os.rename(org_alias, saved_org)
os.symlink(group, org_alias)
try:
    for suffix in ("app", "app/state.json", "app/missing.json"):
        expect("s16-linked-group-" + suffix, os.path.join(org_alias, suffix),
               "org/app" if suffix != "app/missing.json" else "org/app/missing.json",
               ("org/app",) if suffix != "app/missing.json" else (),
               ("org/app", "app"), ("org",), reg=group_reg)
    for holder, want in ((r_open, ("open",)), (os.path.dirname(plain_sub), ("client/plain-conf", "plain-conf"))):
        alias = os.path.join(holder, "s16-group-alias")
        os.symlink(group, alias)
        expect("s16-group-holder-" + os.path.basename(holder), os.path.join(alias, "app", "state.json"),
               "org/app", ("org/app",), want, ("org",), reg=group_reg)
    # Once the group itself is a checkout, its alias is an actual enclosing repo name.
    mkrepo(group)
    expect("s16-linked-enclosing-checkout", os.path.join(org_alias, "app", "state.json"),
           "org/app", ("org/app",), ("org", "org/app", "app"), reg=group_reg)
finally:
    os.unlink(org_alias)
    os.rename(saved_org, org_alias)

# Missing plain holders keep their names regardless of the configured PROJECTS spelling;
# a grouping folder with registered descendants must not borrow that eligibility.
docs_root = os.path.join(T, "s16-docs")
os.makedirs(os.path.join(docs_root, "carry"))
docs_alias = os.path.join(T, "s16-docs-config")
os.symlink(docs_root, docs_alias)
projects_alias = os.path.join(T, "s16-projects-config")
os.symlink(P, projects_alias)
try:
    for root in (docs_root, docs_alias):
        jev.common.PROJECTS = Path(root)
        expect("s16-missing-plain-" + os.path.basename(root), os.path.join(root, "carry", "review-absent.json"),
               "carry/review-absent.json", (), ("carry", "carry/review-absent.json"), reg={})
    for root in (P, projects_alias):
        jev.common.PROJECTS = Path(root)
        expect("s16-missing-group-" + os.path.basename(root), os.path.join(root, "org", "app2"),
               "org/app2", ("org/app2",), ("org/app2", "app2"), ("org",),
               reg={"repos": {"org/app": {}, "org/app2": {}}})
finally:
    jev.common.PROJECTS = Path(P)

# An actual enclosing checkout alias survives a forward link back to its outside holder.
alias_checkout = mkrepo(os.path.join(T, "s16-elsewhere", "innocuous"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(alias_checkout, "to-open.json"))
os.symlink(alias_checkout, os.path.join(r_open, "s16-secret"))
expect("s16-enclosing-alias-outgoing", os.path.join(r_open, "s16-secret", "to-open.json"),
       "open", ("open",), ("s16-secret", "open/s16-secret", "innocuous", "open"))

# Review 1: a link above configured PROJECTS is infrastructure, even when its target is a checkout.
prefix_alias = os.path.join(T, "s16-prefix-alias")
os.symlink(H, prefix_alias)
parent_git = wfile(os.path.join(H, ".git"), "gitdir: unused\n")
real_lstat = os.lstat


def unread_parent_git(path, *args, **kwargs):
    if path == parent_git:
        raise PermissionError(13, "parent metadata must stay above the ceiling", path)
    return real_lstat(path, *args, **kwargs)


try:
    jev.common.PROJECTS = Path(prefix_alias, "projects")
    for unread in (False, True):
        os.lstat = unread_parent_git if unread else real_lstat
        source = os.path.join(prefix_alias, "projects", "open")
        expect("s16-prefix-ceiling-" + str(unread), source, "open", ("open",), ("open",),
               ("s16-prefix-alias", "acct-h", prefix_alias, H), reg=REG)
        got = jev.named(os.path.join(source, "missing.json"), reg=REG)
        check(not got.unknown and "acct-h" not in got.names,
              "a missing source crosses the prefix ceiling: %r" % (got,))
        has(os.path.join(r_notes_real, "s16-to-acct", "projects", "open", "state.json"), "mynotes", "notes")
finally:
    os.lstat = real_lstat
    jev.common.PROJECTS = Path(P)
    os.unlink(parent_git)

# Review 2: a grouping passage may leave an unregistered intermediate checkout through another link.
hop_group = os.path.join(T, "s16-hop-group")
hop_app = mkrepo(os.path.join(hop_group, "app"))
hop_alias = os.path.join(P, "s16-hop-org")
os.symlink(hop_group, hop_alias)
for leaf, dest in (("out.json", os.path.join(r_open, "state.json")), ("out-dir", r_open)):
    os.symlink(dest, os.path.join(hop_app, leaf))
for suffix in ("app/out.json", "app/out-dir/state.json", "app/out-dir/missing.json"):
    got = jev.named(os.path.join(hop_alias, suffix), reg={"repos": {"open": {}}})
    check(not got.unknown and "s16-hop-org" not in got.names and "app" in got.names,
          "an outgoing link restores a grouping basename: %s: %r" % (suffix, got))
mkrepo(hop_group)
has(os.path.join(hop_alias, "app", "out.json"), "s16-hop-org")

# Review 3: Git metadata uses the same enclosing-checkout alias rule as source traces.
meta_owner = os.path.join(P, "s16-meta-owner")
meta_store = os.path.join(T, "s16-meta-store.git")
git("init", "-q", "-b", "main", "--separate-git-dir", meta_store, meta_owner)
meta_enclosing = mkrepo(os.path.join(T, "s16-meta-enclosing", "innocuous"))
os.symlink(meta_store, os.path.join(meta_enclosing, "store-link"))
meta_alias = os.path.join(meta_owner, "secret-alias")
os.symlink(meta_enclosing, meta_alias)
wfile(os.path.join(meta_owner, ".git"), "gitdir: %s\n" % os.path.join(meta_alias, "store-link"))
expect("s16-metadata-enclosing-alias", meta_owner, "s16-meta-owner", ("s16-meta-owner",),
       ("s16-meta-owner/secret-alias", "secret-alias", "innocuous"), reg={"repos": {"s16-meta-owner": {}}})

# Review 4: retain the actual relative suffix through a grouping link, including leading parent hops.
meta_group = os.path.join(T, "s16-meta-group")
os.makedirs(os.path.join(meta_group, "stores"))
meta_group_alias = os.path.join(P, "s16-meta-client")
os.symlink(meta_group, meta_group_alias)
meta_group_owner = os.path.join(P, "s16-meta-group-owner")
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(meta_group, "stores", "repo.git"), meta_group_owner)
wfile(os.path.join(meta_group_owner, ".git"), "gitdir: ../s16-meta-client/stores/repo.git\n")
got = expect("s16-metadata-group-suffix", meta_group_owner, "s16-meta-group-owner", ("s16-meta-group-owner",),
             ("s16-meta-client/stores", "s16-meta-client/stores/repo.git"), reg={"repos": {"s16-meta-group-owner": {}}})
check(sum(common.entry_takes("s16-meta-client/*", n) for n in got.names) >= 2,
      "the metadata grouping suffix must match the real scope-entry rule")
meta_real = os.path.join(T, "s16-meta-real")
os.makedirs(os.path.join(meta_real, "sub"))
os.symlink(os.path.join(meta_real, "sub"), os.path.join(meta_group, "stores", "pop"))
meta_pop_owner = os.path.join(P, "s16-meta-pop-owner")
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(meta_real, "repo.git"), meta_pop_owner)
wfile(os.path.join(meta_pop_owner, ".git"), "gitdir: ../s16-meta-client/stores/pop/../repo.git\n")
expect("s16-metadata-no-text-fold", meta_pop_owner, "s16-meta-pop-owner", ("s16-meta-pop-owner",),
       ("s16-meta-pop-owner",), ("s16-meta-client/stores/repo.git",), reg={"repos": {"s16-meta-pop-owner": {}}})

# Fix round: ordinary parent hops below an alias keep the actual metadata suffix.
os.makedirs(os.path.join(meta_group, "stores", "sub", "deep"))
for prefix in ("../s16-meta-client", meta_group_alias):
    for suffix in ("stores/../stores/repo.git", "stores/sub/../repo.git", "stores/sub/deep/../../repo.git"):
        raw = prefix + "/" + suffix
        wfile(os.path.join(meta_group_owner, ".git"), "gitdir: %s\n" % raw)
        got = expect("s16-metadata-ordinary-pop-" + raw, meta_group_owner,
                     "s16-meta-group-owner", ("s16-meta-group-owner",),
                     ("s16-meta-client/stores", "s16-meta-client/stores/repo.git"),
                     reg={"repos": {"s16-meta-group-owner": {}}})
        check(sum(common.entry_takes("s16-meta-client/*", n) for n in got.names) >= 2,
              "ordinary metadata pops discard alias scope matches: %s: %r" % (raw, got))

# Fix round: chained PROJECTS infrastructure is above the ceiling in its traversal context.
bridge = os.path.join(T, "s16-prefix-bridge")
transit = os.path.join(T, "s16-prefix-transit")
os.makedirs(bridge)
os.makedirs(transit)
os.symlink(P, os.path.join(bridge, "projects"))
os.symlink(H, os.path.join(transit, "waypoint"))
# The .. in a prefix link's own relative target belongs to the prefix's passage and does not end it.
relative = os.path.join(T, "s16-prefix-relative")
os.makedirs(relative)
os.symlink(os.path.join("..", os.path.basename(H)), os.path.join(relative, "waypoint"))
os.symlink(os.path.join(r_outside, "f.json"), os.path.join(r_open, "s16-prefix-out.json"))
os.symlink(os.path.join(r_outside, "absent.json"), os.path.join(r_open, "s16-prefix-missing.json"))
# A link below PROJECTS leading out by .. is an ordinary source there, held to the ceiling as its absolute twin is.
os.symlink(os.path.relpath(os.path.join(r_outside, "f.json"), r_open), os.path.join(r_open, "s16-prefix-rel-out.json"))
for tag, target, holder in (("bridge", bridge, bridge), ("relative", os.path.join(relative, "waypoint"), relative),
                            ("transit", os.path.join(transit, "waypoint"), transit)):
    alias = os.path.join(T, "s16-prefix-chain-" + tag)
    os.symlink(target, alias)
    holder_git = wfile(os.path.join(holder, ".git"), "gitdir: unused\n")
    independent = os.path.join(holder, "independent.json")
    os.symlink(os.path.join(alias, "projects", "open", "state.json"), independent)
    parent_reads = []

    def prefix_metadata(path, *args, **kwargs):
        if path == holder_git:
            parent_reads.append(path)
            if unread:
                raise PermissionError(13, "intermediate prefix metadata", path)
        return real_lstat(path, *args, **kwargs)

    try:
        jev.common.PROJECTS = Path(alias, "projects")
        os.lstat = prefix_metadata
        for unread in (False, True):
            for suffix in ("open", "open/state.json", "open/missing.json", "open/s16-prefix-out.json", "open/s16-prefix-rel-out.json",
                           "open/s16-prefix-missing.json"):
                parent_reads.clear()
                source = os.path.join(alias, "projects", suffix)
                got = jev.named(source, reg={"repos": {"open": {}}})
                check(not got.unknown and got.keys == (() if "missing" in suffix or "out.json" in suffix else ("open",)),
                      "chained PROJECTS prefix changes source identity: %s: %r" % (source, got))
                if "s16-prefix-" in suffix:
                    check("open" in got.names and "outside-clone" in got.names,
                          "a source leaving chained PROJECTS loses a real holder: %r" % (got,))
                check(not parent_reads and not ({holder, os.path.basename(holder)} & set(got.names)),
                      "chained PROJECTS prefix discovers parent metadata: %s: %r" % (source, got))
            got = jev.named(independent, reg={"repos": {"open": {}}})
            check(got.unknown if unread else os.path.basename(holder) in got.names,
                  "an independently traversed external holder lost its metadata: %r" % (got,))
        if tag == "transit":
            # The very same infrastructure link can be used independently, outside PROJECTS.
            os.lstat = real_lstat
            wfile(os.path.join(H, "s16-independent.json"))
            has(os.path.join(transit, "waypoint", "s16-independent.json"), os.path.basename(transit))
    finally:
        os.lstat = real_lstat
        jev.common.PROJECTS = Path(P)

# Fix round: propagate checkout passages back through a linked intermediate checkout.
linked_group = os.path.join(T, "s16-linked-hop-group")
linked_app = mkrepo(os.path.join(T, "s16-linked-hop-app"))
os.makedirs(linked_group)
os.symlink(linked_app, os.path.join(linked_group, "app"))
os.makedirs(os.path.join(linked_app, "sub"))
os.symlink(os.path.join(linked_app, "sub"), os.path.join(linked_group, "app-sub"))
linked_alias = os.path.join(P, "s16-linked-hop-org")
os.symlink(linked_group, linked_alias)
for leaf, dest in (("out.json", os.path.join(r_open, "state.json")), ("out-dir", r_open)):
    os.symlink(dest, os.path.join(linked_app, leaf))
    os.symlink(dest, os.path.join(linked_app, "sub", leaf))
for suffix in ("app", "app/out.json", "app/out-dir/state.json", "app/out-dir/missing.json",
               "app-sub/out.json", "app-sub/out-dir/missing.json"):
    got = jev.named(os.path.join(linked_alias, suffix), reg={"repos": {"open": {}}})
    check(not got.unknown and "s16-linked-hop-org" not in got.names and "s16-linked-hop-app" in got.names,
          "a linked intermediate checkout restores the grouping basename: %s: %r" % (suffix, got))
mkrepo(linked_group)
has(os.path.join(linked_alias, "app", "out.json"), "s16-linked-hop-org", "s16-linked-hop-app")

# Confirmed review: a trailing slash in a link target requires a directory.
for tag, target, bad in (("bad-abs", os.path.join(r_open, "state.json") + "/", True),
                         ("bad-rel", "state.json//", True),
                         ("file", "state.json", False), ("dir", "sub/", False)):
    link = os.path.join(r_open, "s16-target-slash-" + tag)
    os.symlink(target, link)
    got = jev.named(link, reg={"repos": {"open": {}}})
    check(not got.unknown and got.keys == (() if bad else ("open",))
          and got.checkout == (None if bad else r_open),
          "a target's directory requirement changes checkout identity: %s: %r" % (tag, got))
    chain = os.path.join(T, "s16-target-slash-chain-" + tag)
    os.symlink(link, chain)
    got = jev.named(chain, reg={"repos": {"open": {}}})
    check(not got.unknown and got.keys == (() if bad else ("open",))
          and got.checkout == (None if bad else r_open),
          "a chained target loses its directory requirement: %s: %r" % (tag, got))

# Confirmed review: the same prefix link can be independent before a later PROJECTS passage.
repeat_alias = os.path.join(T, "s16-prefix-chain-transit")
repeat_return = os.path.join(H, "s16-prefix-return.json")
os.symlink(os.path.join(repeat_alias, "projects", "open", "state.json"), repeat_return)
repeat_source = os.path.join(transit, "waypoint", "s16-prefix-return.json")
repeat_outer = os.path.join(T, "s16-prefix-outer.json")
os.symlink(repeat_source, repeat_outer)
repeat_from_proj = os.path.join(r_open, "s16-prefix-revisit.json")
os.symlink(repeat_source, repeat_from_proj)
holder_git = os.path.join(transit, ".git")
try:
    jev.common.PROJECTS = Path(repeat_alias, "projects")
    os.lstat = prefix_metadata
    for unread in (False, True):
        for source in (repeat_source, repeat_outer, os.path.join(repeat_alias, "projects", "open", "s16-prefix-revisit.json")):
            got = jev.named(source, reg={"repos": {"open": {}}})
            check(got.unknown if unread else (not got.unknown and "s16-prefix-transit" in got.names),
                  "tuple membership suppresses an independent prefix-link occurrence: %s: %r" % (source, got))
    # A parent traversal ends the earlier passage even when every link is a configured prefix link.
    for folder in (transit, relative):
        stem = os.path.basename(folder)
        repeat_alias = os.path.join(T, stem.replace("prefix-", "prefix-chain-"))
        jev.common.PROJECTS = Path(repeat_alias, "projects")
        holder_git = os.path.join(folder, ".git")
        parent_return = os.path.join(folder, "waypoint", "..", stem, "waypoint", "projects", "open")
        parent_chain = os.path.join(T, stem + "-parent-chain")
        os.symlink(parent_return, parent_chain)
        for unread in (False, True):
            for source in (parent_return, parent_chain,
                           os.path.join(repeat_alias, "..", stem, "waypoint", "projects", "open")):
                parent_reads.clear()
                got = jev.named(source, reg={"repos": {"open": {}}})
                check(got.unknown if unread else (not got.unknown and got.keys == ("open",) and stem in got.names),
                      "parent traversal suppresses an independent PROJECTS-prefix holder: %s: %r" % (source, got))
                check(bool(parent_reads), "the independent parent-traversed holder's metadata was not read: " + source)
        # A path that leaves PROJECTS again by its own .. has no ceiling there: the prefix's holder is one it only met.
        leaving = os.path.join(folder, "waypoint", "projects", "open", "..", "..", "s16-independent.json")
        leaving_link = os.path.join(T, stem + "-leaving-link")
        os.symlink(leaving, leaving_link)
        for unread in (False, True):
            for source in (leaving, leaving_link):
                got = jev.named(source, reg={"repos": {"open": {}}})
                check(got.unknown if unread else (not got.unknown and not got.keys and stem in got.names),
                      "a path leaving PROJECTS loses the holder it met on the way: %s: %r" % (source, got))
finally:
    os.lstat = real_lstat
    jev.common.PROJECTS = Path(P)

# Confirmed review: plain suffix ancestors below a directory alias supply their logical names.
wfile(os.path.join(meta_group, "private", "state.json"))
os.makedirs(os.path.join(meta_group, "private", "sub"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(meta_group, "private", "out.json"))
plain_chain = os.path.join(P, "s16-plain-alias-chain")
os.symlink(os.path.join(meta_group_alias, "private", "out.json"), plain_chain)
for suffix in ("private", "private/state.json", "private/missing.json", "private/sub/../state.json", "private/out.json"):
    has(os.path.join(meta_group_alias, suffix), "s16-meta-client/private", "private")
has(plain_chain, "s16-meta-client/private", "private")
plain_git = mkrepo(os.path.join(T, "s16-plain-alias-git"))
wfile(os.path.join(plain_git, "private", "state.json"))
wfile(os.path.join(plain_git, "sub", "private", "state.json"))
for tag, target in (("root", plain_git), ("sub", os.path.join(plain_git, "sub"))):
    alias = os.path.join(P, "s16-plain-alias-" + tag)
    os.symlink(target, alias)
    got = jev.named(os.path.join(alias, "private", "state.json"), reg={"repos": {"open": {}}})
    check(not got.unknown and "private" not in got.names,
          "a checkout subdirectory gains a plain logical basename: %r" % (got,))

# Confirmed WRONG: metadata needs logical ancestors above the immediate store parent.
ancestor_owner = os.path.join(P, "s16-meta-ancestor-owner")
ancestor_stores = os.path.join(meta_group, "private-conf", "stores")
os.makedirs(ancestor_stores)
os.makedirs(os.path.join(meta_group, "private-conf", "sub"))
git("init", "-q", "-b", "main", "--separate-git-dir", os.path.join(ancestor_stores, "repo.git"), ancestor_owner)
for prefix in (meta_group_alias, "../s16-meta-client"):
    for suffix in ("private-conf/stores/repo.git", "private-conf/sub/../stores/repo.git"):
        raw = prefix + "/" + suffix
        wfile(os.path.join(ancestor_owner, ".git"), "gitdir: %s\n" % raw)
        got = expect("s16-metadata-higher-ancestor-" + raw, ancestor_owner,
                     "s16-meta-ancestor-owner", ("s16-meta-ancestor-owner",),
                     ("s16-meta-client/private-conf", "private-conf"),
                     reg={"repos": {"s16-meta-ancestor-owner": {}}})
        check(any(common.entry_takes("s16-meta-client/*-conf", n) for n in got.names),
              "metadata loses the higher ancestor's scope match: %s: %r" % (raw, got))
suppressed_store = os.path.join(plain_git, "sub", "private-conf", "stores", "repo.git")
os.makedirs(os.path.dirname(suppressed_store))
suppressed_owner = os.path.join(P, "s16-meta-suppressed-owner")
git("init", "-q", "-b", "main", "--separate-git-dir", suppressed_store, suppressed_owner)
wfile(os.path.join(suppressed_owner, ".git"), "gitdir: ../s16-plain-alias-sub/private-conf/stores/repo.git\n")
expect("s16-metadata-checkout-suppression", suppressed_owner,
       "s16-meta-suppressed-owner", ("s16-meta-suppressed-owner",), ("s16-plain-alias-git",),
       ("private-conf", "s16-plain-alias-sub/private-conf"), reg={"repos": {"s16-meta-suppressed-owner": {}}})

# Confirmed WRONG: an outgoing file link is not a descendant checkout passage.
plain_out = os.path.join(T, "s16-plain-file-out")
os.makedirs(plain_out)
plain_out_alias = os.path.join(P, "s16-file-client")
os.symlink(plain_out, plain_out_alias)
for leaf, target in (("out.json", "state.json"), ("out-missing.json", "s16-file-absent.json")):
    os.symlink(os.path.join(r_open, target), os.path.join(plain_out, leaf))
    got = jev.named(os.path.join(plain_out_alias, leaf), reg={"repos": {"open": {}}})
    check(not got.unknown and "s16-file-client" in got.names,
          "an outgoing file link suppresses its plain folder alias: %r" % (got,))
plain_app = mkrepo(os.path.join(plain_out, "app"))
os.symlink(os.path.join(r_open, "state.json"), os.path.join(plain_app, "out.json"))
got = jev.named(os.path.join(plain_out_alias, "app", "out.json"), reg={"repos": {"open": {}}})
check(not got.unknown and "app" in got.names and "s16-file-client" not in got.names,
      "a real descendant checkout restores a grouping basename: %r" % (got,))
mkrepo(plain_out)
has(os.path.join(plain_out_alias, "app", "out.json"), "s16-file-client", "app")

# A Git pointer file lends its parents' names, never its filename as a bare repo name.
pointer_owner = os.path.join(P, "s16-pointer-owner")
pointer_store = os.path.join(T, "s16-pointer-store.git")
git("init", "-q", "-b", "main", "--separate-git-dir", pointer_store, pointer_owner)
pointer_markers = os.path.join(P, "s16-pointer-markers")
pointer_file = wfile(os.path.join(pointer_markers, "secret"), "gitdir: %s\n" % pointer_store)
pointer_alias = os.path.join(P, "s16-pointer-alias")
os.symlink(pointer_markers, pointer_alias)
pointer_dotgit = os.path.join(pointer_owner, ".git")
pointer_link = os.path.join(P, "s16-pointer-file-link")
pointer_outer = os.path.join(P, "s16-pointer-outer-link")
os.symlink(pointer_file, pointer_link)
os.symlink("s16-pointer-file-link", pointer_outer)
for raw in (pointer_file, os.path.join(pointer_alias, "secret"), "../s16-pointer-alias/secret",
            pointer_link, "../s16-pointer-file-link", pointer_outer):
    os.unlink(pointer_dotgit)
    os.symlink(raw, pointer_dotgit)
    expect("s16-metadata-pointer-" + raw, pointer_owner, "s16-pointer-owner", ("s16-pointer-owner",),
           ("s16-pointer-markers",), ("secret", "s16-pointer-file-link", "s16-pointer-outer-link"),
           reg={"repos": {"s16-pointer-owner": {}}})

if FAILS:
    print("\n".join("FAIL: " + f for f in FAILS))
    sys.exit(1)
print("ok")
