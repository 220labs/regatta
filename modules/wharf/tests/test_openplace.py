"""Offline cases for lib/openplace.py, the rule that says whether a folder is an open checkout (mirror-push-split S1):
every place of the held findings standing and removed, what the registry and the guard list refuse, git's own errors, and
that nothing below the network root is ever looked up, by the module or by the git it runs. Real git over synthetic
folders in a scratch folder of the suite's own, whose name has an uppercase letter, as a Mac's `/Users` has."""
from __future__ import annotations

import builtins
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

MOD = Path(__file__).resolve().parents[1]
_scratch = tempfile.TemporaryDirectory(prefix="Op-")
T = Path(_scratch.name).resolve()
unittest.addModuleCleanup(_scratch.cleanup)
CFG, REAL, P, NAS, OUT = T / "cfg", T / "real", T / "projects", T / "net", T / "Work"
for _d in (T / "u", CFG / "regatta", CFG / "wharf", CFG / "lighthouse", REAL, NAS, OUT):
    _d.mkdir(parents=True)
P.symlink_to(REAL)   # the projects folder is a link, as on one of the Macs
(CFG / "lighthouse" / "nas").write_text(f"{NAS}\n")
(CFG / "regatta" / "guarded").write_text("tool\nacme/hidden\nunlisted\n")
(T / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "REGATTA", "DISPATCH", "GIT_", "XDG_"))}
ENV.update(HOME=str(T / "u"), REGATTA_CONFIG=str(CFG), REGATTA_PROJECTS=str(P), GIT_CONFIG_GLOBAL=str(T / "gitconfig"))
os.environ.clear()   # before the core loads: it binds its config dir once, at import
os.environ.update(ENV)
sys.path[:0] = [str(MOD / "lib"), str(MOD.parent / "regatta" / "hooks"), str(MOD.parent / "regatta" / "tests")]
import own_config  # noqa: E402
own_config.own(str(T), "test_openplace.py")
import common  # noqa: E402
import nolookup  # noqa: E402
import openplace  # noqa: E402

common.PROJECTS = P
openplace.GIT_WAIT = 60   # a loaded runner's git, traced, is no case here; the timeout has its own
REGISTRY = CFG / "wharf" / "repos.json"
CONF, HOLDS, NO_GIT = "confidential", "holds a confidential place", "no git answer"
NEARER, OTHER, GONE, UNREAD = "nearer .git", "another repository", "gone", "unread"
OPEN = "open"
GIT_READS = ("HEAD", "config", "config.worktree", "commondir", "objects", "refs")   # typed out: one the lib drops fails here
not_root = unittest.skipIf(os.geteuid() == 0, "root reads a mode-0 folder")


def git(at, *args):
    subprocess.run(["git", "-C", str(at), *args], check=True, capture_output=True)


def repo(at, commit=False):
    at.mkdir(parents=True, exist_ok=True)
    git(at, "init", "-q")
    if commit:
        git(at, "commit", "-q", "--allow-empty", "-m", "init")
    return at


def worktree(main, at):
    git(main, "worktree", "add", "-q", "--detach", str(at))
    return at


def link(at, to):
    at.parent.mkdir(parents=True, exist_ok=True)
    at.symlink_to(to)
    return at


def text(at, words):
    at.parent.mkdir(parents=True, exist_ok=True)
    at.write_text(words)
    return at


def register(repos, conf=(), **more):
    """The registry, and the snapshot it gives."""
    repos = repos if isinstance(repos, dict) else dict.fromkeys(repos, {})
    REGISTRY.write_text(json.dumps({"repos": repos, "scopes": {"shut": {"confidential": True, "repos": list(conf)}}, **more}))
    return openplace.snapshot()


class Spy:
    """Every lookup at or below the network root, by the path as typed and by where its links lead: Python's own, and git's
    under strace where the host has it."""
    LSTAT = ("lstat", "readlink")

    def __init__(self):
        self.seen, self.busy, self.gits, self.strace = [], False, 0, shutil.which("strace")
        self.realpath, self.run = os.path.realpath, subprocess.run

    def look(self, name, path, base="/", follow=True):
        if self.busy or isinstance(path, int):
            return
        self.busy = True
        typed = os.path.join(base, os.fsdecode(path))
        folder, last = os.path.split(typed)
        led = self.realpath(typed) if follow else os.path.join(self.realpath(folder), last)
        self.busy = False
        if any((x + "/").startswith(f"{NAS}/") for x in (typed, led)):
            self.seen.append((name, typed))

    def wrap(self, owner, name):
        real, spy = getattr(owner, name), self

        class Call:   # an object: pathlib before 3.10 would bind a function as a method
            def __call__(self, path=".", *a, **kw):
                spy.look(name, path, follow=name not in spy.LSTAT)
                return real(path, *a, **kw)
        return mock.patch.object(owner, name, Call())

    def git(self, cmd, *a, **kw):
        self.gits += 1
        here = cmd[cmd.index("-C") + 1]
        self.look("git -C", here)
        if not self.strace:
            return self.run(cmd, *a, **kw)
        log = T / "strace.log"
        r = self.run([self.strace, "-f", "-qq", "-e", "trace=file", "-o", str(log), *cmd], *a, **kw)
        for line in log.read_text(errors="replace").splitlines():
            m = re.search(r'(\w+)\([^"]*"((?:[^"\\]|\\.)*)"', line)
            if m and m[1] != "execve":
                self.look("git " + m[1], m[2], here, "readlink" not in m[1] and m[1] != "lstat" and "NOFOLLOW" not in line)
                if m[1] == "chdir" and line.rstrip().endswith("= 0"):
                    here = os.path.join(here, m[2])
        return r

    def __enter__(self):
        self.patches = [self.wrap(os, n) for n in ("stat", "lstat", "readlink", "listdir", "scandir")]
        self.patches += [self.wrap(os.path, "realpath"), self.wrap(builtins, "open"), mock.patch.object(subprocess, "run", self.git)]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *_):
        for p in self.patches:
            p.stop()


class Case(unittest.TestCase):
    def setUp(self):
        for folder in (REAL, NAS, OUT):   # each case starts from bare folders
            shutil.rmtree(folder)
            folder.mkdir()
        self.main = repo(REAL / "open", commit=True)

    def says(self, snap, rows):
        """ROWS of (folder, the answer, the open key when it is not `open`), judged under the spy: no lookup reaches the network."""
        with Spy() as spy:
            for at, want, *key in rows:
                with self.subTest(folder=str(at).replace(str(T), "")):
                    self.assertEqual(openplace.place(str(at), snap), (want, (key or ["open"])[0] if want == OPEN else None))
        self.assertEqual(spy.seen, [])
        return spy

    def snap(self, *a, **kw):
        with Spy() as spy:
            out = register(*a, **kw)
        self.assertEqual(spy.seen, [])
        return out


class Shapes(Case):
    """The places of the held findings (the design's shapes.md), standing and then removed."""

    def test_standing_then_removed(self):
        sec, own = repo(REAL / "sec", commit=True), worktree(self.main, self.main / ".claude" / "worktrees" / "own")
        snap = self.snap(["open", "sec", "grp/listed", "sec/in"], ["sec", "open/clients-*", "up-*/listed", "../projects/dotted"])
        empty = self.main / "vol"
        rows = [(worktree(sec, self.main / "w-\U0001f600"), CONF), (repo(self.main / "clone"), OTHER),
                (self.main / "absent", NEARER), (self.main / "hollow", NEARER), (empty, NEARER),
                (self.main / "clients-a", CONF), (worktree(self.main, self.main / "clients-b/w"), CONF),
                (own / "clients-z", CONF), (self.main / "plain", OPEN), (worktree(self.main, OUT / "wt"), OPEN), (own, OPEN),
                (OUT / "scratch", NO_GIT), (sec, CONF), (repo(REAL / "dotted"), CONF)]
        (own / "clients-z").mkdir()
        for d in ("clients-a", "plain", "vol/.git", "absent", "hollow", "none"):
            (self.main / d).mkdir(parents=True, exist_ok=True)
        (OUT / "scratch").mkdir()
        link(self.main / "absent/.git", T / "no-volume")
        link(self.main / "hollow/.git", self.main / "none")
        self.says(snap, rows)
        named = [r for r in rows if r[1] == CONF and "open/clients-" in str(r[0]) or r[0] in (sec, REAL / "dotted")]
        for at, _ in rows:
            shutil.rmtree(at, ignore_errors=True)
        self.says(snap, [(at, CONF if (at, want) in named else GONE) for at, want in rows])   # by its name; else nobody can tell

    def test_a_worktree_of_a_confidential_repo_elsewhere_and_of_an_open_one_inside_it(self):
        sec = repo(REAL / "sec", commit=True)
        inner = repo(sec / "in", commit=True)
        snap = self.snap(["open", "sec", "sec/in"], ["sec"])
        self.says(snap, [(worktree(sec, OUT / "a"), CONF), (worktree(inner, OUT / "b"), CONF), (inner, CONF)])

    def test_a_worktree_whose_git_names_a_gone_folder_until_it_is_repaired(self):
        wt = worktree(self.main, OUT / "wt")
        good = (wt / ".git").read_text()
        snap = self.snap(["open"])
        text(wt / ".git", f"gitdir: {T}/moved/.git/worktrees/wt\n")
        self.says(snap, [(wt, NO_GIT)])
        text(wt / ".git", good)
        self.says(snap, [(wt, OPEN)])

    def test_a_gone_folder_in_each_gits_words(self):
        for words, why in ((b"fatal: not a git repository: /x/.git/worktrees/wt", NO_GIT),   # before git 2.56
                           (b"fatal: gitfile does not point to a valid repository: /x/wt/.git", NO_GIT),   # 2.56
                           (b"fatal: detected dubious ownership in repository at '/x/wt'", UNREAD)):
            with self.subTest(words=words), mock.patch.object(
                    openplace.subprocess, "run", return_value=subprocess.CompletedProcess([], 128, b"", words)), \
                    self.assertRaises(openplace._Not) as told:
                openplace._git("/x/wt")
            self.assertEqual(str(told.exception), why)

    def test_a_plain_folder_that_turned_into_another_repository(self):
        at, snap = self.main / "sub", self.snap(["open"])
        at.mkdir()
        self.says(snap, [(at, OPEN)])
        repo(at)
        self.says(snap, [(at, OTHER)])

    def test_links_by_each_spelling(self):
        # a link up to the group that a glob goes through, a link to a repo, one below a checkout, and one to nowhere
        repo(REAL / "grp/listed")
        repo(REAL / "far")
        link(REAL / "up-1", REAL / "grp")
        link(REAL / "vip-1", REAL / "far")
        link(self.main / "door", OUT)
        snap = self.snap(["open", "grp/listed", "far"], ["up-*/listed", "vip-*"])
        self.says(snap, [(P / "up-1/listed", CONF), (P / "grp/listed", CONF), (REAL / "grp/listed", CONF), (P / "vip-1", CONF),
                         (P / "far", CONF), (P / "grp", HOLDS), (P / "open", OPEN), (P / "open/door", NO_GIT),
                         (f"/{P}/open/", OPEN), (f"{P}/vip-1/../open", OPEN), (P, HOLDS)])

    def test_the_stated_limits(self):
        repo(REAL / "deep")
        link(REAL / "globs-a/b/link", REAL / "deep")
        repo(REAL / "dot")
        link(REAL / "dots/.link", REAL / "dot")
        (self.main / "was-a-clone").mkdir()
        snap = self.snap(["open", "deep", "dot"], ["globs-*", "dots/*"])
        self.says(snap, [(REAL / "globs-a/b/link", CONF), (REAL / "deep", OPEN, "deep"), (REAL / "dots/.link", CONF),
                         (REAL / "dot", OPEN, "dot"), (self.main / "was-a-clone", OPEN)])


class Texts(Case):
    def test_another_letter_case_is_closed(self):
        for at in (REAL / "Rel-a", REAL / "Abs-a", OUT / "Clients-a", REAL / "far", REAL / "Sub-a/Inner"):
            repo(at)
        link(REAL / "Vip-a", REAL / "far")
        snap = self.snap(["open", "Rel-a", "Abs-a", "far", "Sub-a/Inner"],
                         ["rel-*", f"{P}/abs-*", f"{OUT}/clients-*", "vip-*", "sub-*/inner", "LIT"])
        self.says(snap, [(REAL / "Rel-a", CONF), (REAL / "Abs-a", CONF), (OUT / "Clients-a", CONF), (REAL / "far", CONF),
                         (REAL / "Sub-a/Inner", CONF), (REAL / "lit/x", CONF), (str(REAL / "abs-gone").upper(), CONF)])

    def test_two_repositories_whose_names_differ_by_case_alone(self):
        repo(REAL / "Twin")
        one = (REAL / "twin").exists()   # a disk that ignores case
        snap = self.snap(["open", "Twin"])
        self.says(snap, [(REAL / "Twin", OPEN, "Twin"), (repo(REAL / "twin"), OPEN if one else OTHER, "Twin")])

    def test_a_name_with_a_wildcard_and_an_entry_that_climbs(self):
        repo(REAL / "a[1]")
        repo(REAL / "a1")
        link(REAL / "short", REAL / "a[1]")
        snap = self.snap(["open", "a[1]", "a1"], ["x*/../sealed*", "../projects/cli-*", f"{P}/./grp//lit/", "short/in-*"])
        self.says(self.snap(["open", "a[1]", "a1"], ["a[1]", "open/x[2]"]), [
            (REAL / "a[1]", CONF), (worktree(repo(REAL / "a[1]", commit=True), OUT / "wt"), CONF), (REAL / "a1", CONF),
            (self.main, OPEN)])
        self.assertIn(str(REAL / "gone[1]"), self.snap(["gone[1]"], ["gone[1]"]).roots)   # by the key's text: no folder stands
        own = worktree(self.main, OUT / "own")
        (own / "x[2]").mkdir()   # in a worktree alone
        self.says(self.snap(["open"], ["open/x[2]"]), [(own / "x[2]", CONF), (own, OPEN)])
        repo(REAL / "B[1]")
        self.says(self.snap(["open", "B[1]"], ["b[1]"]), [(REAL / "B[1]", CONF)])
        (self.main / "x[2]").mkdir()
        self.says(self.snap(["open"], ["open/x[2]"]), [(self.main / "x[2]", CONF), (self.main, OPEN)])
        self.says(snap, [(REAL / "a[1]/in-gone", CONF), (REAL / "a1/in-gone", GONE),
                         (REAL / "sealed-gone", CONF), (REAL / "cli-gone", CONF), (REAL / "grp/lit", CONF), (REAL / "grp", HOLDS),
                         (REAL / "a[1]", OPEN, "a[1]"), (REAL / "a1", OPEN, "a1")])

    def test_a_host_with_no_network_root(self):
        worktree(self.main, OUT / "clients-wt")
        link(OUT / "way", OUT / "clients-wt")
        (OUT / "clients-plain").mkdir()
        link(OUT / "way2", OUT / "clients-plain")
        with mock.patch.multiple(nolookup, _ROOTS=[], _SPELLED=[]):
            snap = register(["open"], [f"{OUT}/clients-*"])
            self.says(snap, [(OUT / "way", CONF), (OUT / "way2", CONF), (f"/{OUT}/clients-gone", CONF), (f"{OUT}/clients-wt/../../real/open", OPEN)])

    def test_a_glob_takes_a_key_that_lies_outside_the_projects_folder(self):
        side, far = repo(T / "side-sealed"), OUT / "x-sealed"
        self.addCleanup(shutil.rmtree, side)
        snap = self.snap(["open", "../side-sealed", str(far)], ["*-sealed"])
        self.says(snap, [(side, CONF), (worktree(self.main, far / "wt"), CONF), (self.main, OPEN)])
        self.assertLessEqual({str(side), str(far)}, snap.roots)   # what S2's text fence reads
        for key in ("../side-sealed", "../side-sealed/", "../side-sealed/."):
            self.says(self.snap(["open", key], [f"{P}/*-sealed"]), [(side, CONF), (self.main, OPEN)])

    def test_what_no_disk_can_hold_or_is_no_full_path(self):
        self.says(self.snap(["open"]), [(x, NO_GIT) for x in ("", "open", "~", f"{P}/op\0en", f"{P}/\ud800")])
        self.assertEqual(openplace.place(None, self.snap(["open"])), (NO_GIT, None))


class Disk(Case):
    @not_root
    def test_folders_that_cannot_be_read(self):
        snap = self.snap(["open", "sec"], ["sec"])
        shut = [self.main / "m0", repo(self.main / "clone"), repo(self.main / "nested") / ".git"]
        shut[0].mkdir()
        try:
            for at in shut:
                at.chmod(0)
            self.says(snap, [(shut[0] / "..", UNREAD), (shut[0] / "x", UNREAD), (shut[1], UNREAD), (shut[2].parent, NEARER)])
        finally:
            for at in shut:
                at.chmod(0o755)

    @not_root
    def test_a_confidential_entry_that_cannot_be_read_holds_every_open_place(self):
        shut = OUT / "shut"
        for entry in (f"{shut}/*", f"{shut}/link"):
            shut.mkdir(exist_ok=True)
            shut.chmod(0)
            repo(REAL / "sec")
            try:
                self.says(self.snap(["open", "sec"], ["sec", entry]),
                          [(self.main, UNREAD), (REAL / "sec", CONF), (OUT, NO_GIT if "*" in entry else HOLDS)])
            finally:
                shut.chmod(0o755)

    @not_root
    def test_a_glob_that_takes_a_link_nobody_can_follow(self):
        far, shut = repo(REAL / "far"), OUT / "shut"
        link(shut / "l", far)
        link(REAL / "vip-1", shut / "l")
        link(REAL / "v[1]", shut / "l")
        link(REAL / "grp/x-sealed", shut / "l")   # a glob takes this key by its text alone: it lists no folder that deep
        for mode, entry in ((0o444, f"{shut}/*"), (0, "vip-*"), (0, "v[1]"), (0, "*-sealed")):
            self.says(self.snap(["open", "far", "grp/x-sealed"], [entry]), [(far, CONF)])
            shut.chmod(mode)
            try:
                self.says(self.snap(["open", "far", "grp/x-sealed"], [entry]), [(far, UNREAD)])
            finally:
                shut.chmod(0o755)

    def test_a_climb_out_of_what_does_not_stand(self):
        link(self.main / "nowhere", T / "missing")
        link(self.main / "loop1", self.main / "loop2")
        link(self.main / "loop2", self.main / "loop1")
        text(self.main / "file", "")
        snap = self.snap(["open"])
        self.says(snap, [(self.main / x / "..", GONE) for x in ("nowhere", "loop1", "file", "none")] + [(self.main / "file", GONE)])


class Git(Case):
    def test_repositories_that_are_no_registered_checkout(self):
        torn, bare = repo(REAL / "torn"), OUT / "bare.git"
        text(torn / ".git/config", "[broken\n")
        git(T, "init", "-q", "--bare", str(bare))
        git(T, "init", "-q", f"--separate-git-dir={OUT}/store", str(REAL / "apart"))
        snap = self.snap(["open", "torn", "apart"])
        self.says(snap, [(torn, UNREAD), (bare, OTHER), (self.main / ".git/refs", OTHER), (repo(REAL / "unlisted-here"), OTHER),
                         (REAL / "apart", OTHER)])

    def test_a_git_that_fails_or_never_ends(self):
        snap = self.snap(["open", "sec"], ["sec"])
        stub = text(T / "stub/git", "#!/bin/sh\nexit 1\n")
        stub.chmod(0o755)
        with mock.patch.dict(os.environ, PATH=f"{stub.parent}:{os.environ['PATH']}"):
            self.assertEqual(openplace.place(str(self.main), snap), (UNREAD, None))
            text(stub, "#!/bin/sh\nexec sleep 30\n")
            with mock.patch.object(openplace, "GIT_WAIT", 0.3):
                self.assertEqual(openplace.place(str(self.main), snap), (UNREAD, None))
        with mock.patch.dict(os.environ, PATH=str(T / "none")):
            self.assertEqual(openplace.place(str(self.main), snap), (UNREAD, None))
            self.assertEqual(openplace.place(str(REAL / "sec"), snap), (CONF, None))


class Network(Case):
    def test_folders_and_entries_there(self):
        for at, to in (("sealed-link", "x"), ("clients-n", "share"), ("away", "repo"), ("nets-1", "n1")):
            link(REAL / at, NAS / to)
        link(OUT / "in", NAS / "deep")
        for d in ("dotted", "back"):
            repo(REAL / d)
        snap = self.snap(["open", "away", "dotted", "back", "sealed-link"],
                         [f"{NAS}/sec", f"{NAS}/glob-*", "clients-*/sub", f"{NAS}/s/../../projects/dotted", f"{OUT}/in/lit",
                          "sealed-link", f"{NAS}/g*/../../real/back", "nets-*"])
        self.says(snap, [(NAS / "any", NO_GIT), (OUT / "in/x", NO_GIT), (NAS / "sec/f", CONF), (NAS / "glob-1/x", CONF),
                         (NAS / "share/sub/x", CONF), (P / "clients-n/sub", CONF), (P / "clients-n", NO_GIT), (OUT / "in/lit", CONF),
                         (NAS / "deep/lit", CONF), (REAL / "dotted", CONF), (REAL / "back", CONF), (P / "away", NO_GIT), (NAS / "n1/x", CONF),
                         (P / "sealed-link", CONF), (NAS, HOLDS), (NAS / "s/../../projects/open", OPEN),
                         (f"{OUT}/none/{'../' * 2}net/s/../../projects/open", GONE)])

    def test_a_git_folder_that_leads_there_never_reaches_git(self):
        rows = {"file": f"{NAS}/m/.git/worktrees/w", "through": f"{NAS}/../real/open/.git", "common": f"{OUT}/gd", "deep": f"{OUT}/gd2"}
        for name, to in rows.items():
            text(REAL / name / ".git", f"gitdir: {to}\n")
        text(OUT / "gd/commondir", f"{NAS}/m/.git\n")
        text(OUT / "gd2/commondir", "../shared\n")
        link(OUT / "shared/refs", NAS / "refs")
        link(REAL / "linked/.git", NAS / "m/.git")
        for part in GIT_READS:
            at = repo(REAL / part) / ".git" / part
            if at.is_dir():
                shutil.rmtree(at)
            at.unlink(missing_ok=True)
            link(at, NAS / part)
        (REAL / "linked/below").mkdir()
        bare, folders = self.main / "bare", [*rows, "linked", "linked/below", *GIT_READS]
        git(T, "init", "-q", "--bare", str(bare))
        shutil.rmtree(bare / "objects")
        link(bare / "objects", NAS / "objects")
        text(OUT / "x/HEAD", "ref: refs/heads/main\n")
        text(OUT / "x/commondir", f"{NAS}/m\n")
        link(OUT / "y/HEAD", NAS / "HEAD")
        spy = self.says(self.snap(["open", *folders]), [(at, NO_GIT) for at in (
            *(REAL / f for f in folders), bare, bare / "refs", OUT / "x", OUT / "y")])
        self.assertEqual(spy.gits, 0)
        link(self.main / "plain/objects", NAS / "objects")   # no HEAD beside it: git reads nothing of it
        self.says(self.snap(["open"]), [(self.main / "plain", OPEN)])

    def test_a_worktrees_place_in_its_main_checkout_leads_there(self):
        wt = worktree(self.main, OUT / "wt")
        (wt / "data").mkdir()
        link(self.main / "data", NAS / "data")
        self.says(self.snap(["open"]), [(wt / "data", OPEN), (self.main / "data", NO_GIT)])
        (self.main / "data").unlink()
        link(self.main / "data", T.parent / f"{T.name}-none/projects/gone-l")   # the core reads it as the link here
        link(REAL / "gone-l", NAS / "l")
        self.says(self.snap(["open"]), [(wt / "data", OPEN)])

    def test_a_worktrees_place_in_its_main_checkout_is_a_link_to_a_closed_repo(self):
        at = worktree(self.main, OUT / "wt") / "data"
        at.mkdir()
        repo(REAL / "sec")
        link(self.main / "data", REAL / "sec")
        self.says(self.snap(["open", "sec"], ["sec"]), [(at, CONF), (at.parent, OPEN)])
        for _ in range(2):   # with the core's guard, then with the text guard alone
            self.says(self.snap(["open", "sec"], guarded=["sec"]), [(at, "guarded"), (at.parent, OPEN)])
            (REAL / "transcripts").is_symlink() or link(REAL / "transcripts", NAS / "transcripts")

    def test_a_typed_path_whose_fold_leads_there(self):
        link(OUT / "l", self.main / "a")
        (self.main / "a").mkdir()
        (self.main / "x").mkdir()
        link(OUT / "x", NAS / "x")
        self.says(self.snap(["open", f"{OUT}/l/../x"]), [(f"{OUT}/l/../x", OPEN)])

    def test_names_and_keys_that_pass_through_there(self):
        for d in ("foo", "bar", "sl\\x"):
            repo(REAL / d)
        link(REAL / "nl", NAS)
        link(REAL / "sl", NAS / "share")
        link(REAL / "thru", f"{NAS}/x/../../real/foo")
        for key in (f"../{NAS.name}/x/../../projects/foo", "nl/../projects/foo", "thru", f"{NAS}/x/../../real/foo", "sl\\x"):
            for more in ({"repos": ["open", "bar", key]}, {"repos": ["open", "bar"], "guarded": [key]}):
                with self.subTest(more=more):
                    snap, listed = self.snap(**more), "guarded" in more
                    self.says(snap, [(self.main, OPEN), (REAL / "bar", OPEN, "bar")])
                    at = REAL / ("sl\\x" if "sl" in key else "foo")
                    self.says(snap, [(at, OTHER if listed or key[0] == "/" else OPEN, key)])
        shutil.rmtree(REAL / "sl\\x")
        self.says(self.snap(["open"]), [(worktree(self.main, REAL / "sl\\x"), OPEN)])   # the core reads it as `sl/x`
        for at in ("n ", "open/d "):   # the core strips each
            (REAL / at).mkdir()
            link(REAL / at.strip(), NAS / "share")
        repo(REAL / "n ")
        for key in ("n ", " n", f" {NAS}/share"):
            self.says(self.snap(["open", key]), [(self.main / "d ", OPEN), (REAL / "n ", OPEN if key == "n " else OTHER, "n ")])
        # the core looks up a path's folded text, and reads another home's projects folder as this one
        link(REAL / "gone-l", NAS / "l")
        home = T.parent / f"{T.name}-other"
        self.addCleanup(shutil.rmtree, home)
        far = repo(home / "projects/gone-l")
        self.says(self.snap(["open", str(far), f"{P}/bar/../gone-l"]), [(self.main, OPEN), (far, OTHER)])
        self.says(self.snap(["open"]), [(worktree(self.main, home / "projects/gone-l/wt"), OPEN)])
        with mock.patch.object(common, "PROJECTS", NAS / "x/../../projects"):
            self.says(self.snap(["open"], ["sec"], guarded=["bar"]), [(self.main, OPEN), (REAL / "sec", CONF)])

    def test_the_spy_reports_a_lookup(self):
        link(OUT / "in", NAS)
        at = repo(REAL / "objects")
        shutil.move(at / ".git/objects", NAS / "objects")
        link(at / ".git/objects", NAS / "objects")
        with Spy() as spy:
            os.path.lexists(OUT / "in/x")
            self.assertEqual([n for n, _ in spy.seen], ["lstat"])
            openplace._git(str(at))
        self.assertEqual(any(n.startswith("git ") for n, _ in spy.seen), bool(spy.strace))

    def test_the_projects_folder_itself_there(self):
        with mock.patch.object(common, "PROJECTS", NAS / "projects"):
            snap = self.snap(["open", "sec"], ["sec", "cli-*"])
            self.says(snap, [(NAS / "projects/open", NO_GIT), (NAS / "projects/cli-1", CONF), (self.main, OTHER)])

    def test_literal_wildcard_tail_entering_the_network_root(self):
        link(REAL / "a[p]", T)
        snap = self.snap(["open"], ["a[p]/net/sub"])
        self.assertIn(str(NAS / "sub"), snap.closed)
        self.says(snap, [(P / "a[p]/net/sub", CONF), (NAS / "sub", CONF), (self.main, OPEN)])

    def test_literal_wildcard_folded_and_intermediate_symlink_spellings(self):
        (REAL / "B[1]").mkdir()
        (OUT / "d1").mkdir()
        (OUT / "d2/c").mkdir(parents=True)
        link(REAL / "a[1]", OUT / "d1")
        link(OUT / "d1/b", OUT / "d2")
        link(OUT / "d2/n", NAS / "leaf")
        snap = self.snap(["open"], ["b[1]", "a[1]/b/c", "a[1]/b/n"])
        self.assertIn(str(REAL / "B[1]"), snap.closed)
        self.assertIn(str(OUT / "d1/b/c"), snap.closed)
        self.assertIn(str(OUT / "d1/b/n"), snap.closed)
        self.assertIn(str(NAS / "leaf"), snap.closed)
        self.says(snap, [(OUT / "d1/b/c", CONF), (OUT / "d1/b/n", CONF), (self.main, OPEN)])

    def test_literal_wildcard_nas_brackets_and_symlink_before_dotdot(self):
        link(REAL / "a[1]", NAS / "x")
        snap_br = self.snap(["open"], ["a[1]/b[2]"])
        self.assertIn(str(NAS / "x/b[2]"), snap_br.closed)
        self.says(snap_br, [(P / "a[1]/b[2]", CONF), (NAS / "x/b[2]", CONF), (NAS / "x/b2", NO_GIT), (self.main, OPEN)])

        (self.main / "deep/sub").mkdir(parents=True)
        (self.main / "deep/sec").mkdir(parents=True)
        (REAL / "a[d]").mkdir()
        link(REAL / "a[d]/b", self.main / "deep/sub")
        snap_dd = self.snap(["open"], ["a[d]/b/../sec"])
        self.says(snap_dd, [(self.main / "deep/sec", CONF), (self.main, OPEN)])


class Guarded(Case):
    def names(self, **more):
        for k in ("oss/tool", "oss/slug", "oss/hidden-tool", "oss/shared", "aliased", "oss/twin", "oss/url", "sec", "unlisted"):
            repo(REAL / k)
        for k in ("hidden-tool", "g2"):
            link(REAL / k, NAS / k)
        link(REAL / "alias", REAL / "aliased")
        repos = {**dict.fromkeys(["open", "oss/tool", "hidden-tool", "oss/hidden-tool", "sec"], {}),
                 "oss/slug": {"github": "acme/hidden"}, "g2": {"github": "acme/shared"}, "oss/shared": {"github": "acme/shared"},
                 "aliased": {"github": "acme/twin"}, "oss/twin": {"github": "https://github.com/acme/twin.git"},
                 "oss/url": {"github": "acme/url"}}
        return self.snap(repos, ["sec"], **more)

    def rows(self):
        kept = ("oss/tool", "oss/slug", "oss/hidden-tool", "oss/shared", "aliased", "oss/twin", "oss/url")
        return [(REAL / k, "guarded") for k in kept] + [
            (REAL / "sec", CONF), (REAL / "unlisted", OTHER), (self.main, OPEN), (worktree(self.main, OUT / "tool"), "guarded"),
            (worktree(self.main, OUT / "acme/hidden"), "guarded"),
            (worktree(self.main, OUT / "wt"), OPEN)]

    def test_names_slugs_and_links_here_and_on_the_network(self):
        self.says(self.names(guarded=["hidden-tool", "g2", "alias", "https://github.com/acme/url"]), self.rows())

    def test_the_text_guard_alone_withholds_what_the_core_does(self):
        for k in ("aliased", "twin", "grp/in", "other", "byt", "byt2"):
            repo(REAL / k)
        for at, to in (("alias", REAL / "aliased"), ("lnk", OUT / "tool"), ("grpl", REAL / "grp")):
            link(REAL / at, to)
        repo(OUT / "tool")
        repos = {"open": {}, "aliased": {"github": "acme/a"}, "oss/a": {"github": "acme/a"}, "lnk": {"github": "acme/x"},
                 "twin": {"github": "acme/x"}, "grpl": {"github": "acme/hidden"}, "grp/in": {"github": "acme/in"},
                 "other": {"github": "acme/in"}, "byt": {}, "byt2": {}, "far-off": {},
                 "by-home": {"github": "acme/h"}, f"{T.parent}/elsewhere/projects/lnk": {"github": "acme/h"},
                 "byt3": {}, f"{REAL}/byt3/.claude" + "/worktrees/q": {"github": "acme/x"}}
        there = f"{T.parent}/elsewhere/projects/far-off"   # another home's projects folder
        kept = [repo(REAL / k) for k in ("oss/a", "aliased", "twin", "grp/in", "other", "byt", "byt3", "far-off", "by-home")] + [
            OUT / "tool", self.main / ".claude" / "worktrees" / "own" / "acme" / "hidden"]
        kept[-1].mkdir(parents=True)
        rows = [*((at, "guarded") for at in kept), (self.main, OPEN), (REAL / "byt2", OPEN, "byt2")]
        with mock.patch.object(common, "repo_action_guard", wraps=common.repo_action_guard) as core:
            for built in (1, 1):   # with the core's guard, then with `transcripts` on the network: it is not built again
                self.says(self.snap(repos, guarded=["alias", there, f"{REAL}/byt/.claude" + "/worktrees/x"]), rows)
                self.assertEqual(core.call_count, built)
                (REAL / "transcripts").is_symlink() or link(REAL / "transcripts", NAS / "transcripts")

    def test_an_address_that_only_a_repo_on_the_network_gives(self):
        link(REAL / "far", NAS / "far")
        repo(REAL / "near")
        repos = {"open": {}, "far": {"github": "acme/far"}, "near": {"github": "https://github.com/acme/far"}}
        for listed in (["open", "far"], ["open", "far", "near"]):
            self.says(self.snap({k: repos[k] for k in listed}, guarded=["https://github.com/acme/far"]),
                      [(self.main, OPEN), (REAL / "near", "guarded" if "near" in listed else OTHER)])

    def test_a_key_whose_links_lead_round_withholds_its_aliases(self):
        link(REAL / "loopa", REAL / "loopb")
        link(REAL / "loopb", REAL / "loopa")
        self.says(self.snap({"open": {"github": "acme/o"}, "loopa": {"github": "acme/o"}}), [(self.main, "guarded")])
        self.says(self.snap(["open", "loopa"]), [(self.main, OPEN)])


class Refusals(Case):
    def test_a_registry_or_guard_list_that_does_not_read(self):
        guard, kept = CFG / "regatta/guarded", (CFG / "regatta/guarded").read_text()
        good = {"repos": {"open": {}}, "scopes": {}}
        torn = ["{", "[]", '{"repos":' + "[" * 200000, *(json.dumps({**good, **bad}) for bad in (
            {"repos": []}, {"scopes": 5}, {"guarded": "x"}, {"guarded": [1]}, {"repos": {"a\0b": {}}},
            {"scopes": {"s": {"confidential": True, "repos": 5}}}))]
        for words in torn:
            with self.subTest(registry=words[:60]):
                REGISTRY.write_text(words)
                self.assertRaises(openplace.Refused, openplace.snapshot)
        self.addCleanup(guard.write_text, kept)
        REGISTRY.write_text(json.dumps(good))
        guard.write_bytes(b"\xff\xfe\xff")
        self.assertRaises(openplace.Refused, openplace.snapshot)
        guard.write_text("https://github.com/acme/nobodys\n")   # nothing says which repo it means, the core's guard built or not
        for _ in range(2):
            self.assertRaises(openplace.Refused, openplace.snapshot)
            (REAL / "transcripts").is_symlink() or link(REAL / "transcripts", NAS / "transcripts")

    def test_a_missing_registry(self):
        REGISTRY.unlink(missing_ok=True)
        self.says(openplace.snapshot(), [(self.main, OTHER)])   # none was ever installed: nothing is open
        with mock.patch.dict(os.environ, CLAUDE_REPOS_JSON=str(T / "gone.json")):
            self.assertRaises(openplace.Refused, openplace.snapshot)
        overlay = text(CFG / "regatta/overlay", "")
        self.addCleanup(overlay.unlink)
        self.assertRaises(openplace.Refused, openplace.snapshot)


if __name__ == "__main__":
    unittest.main(verbosity=1)
