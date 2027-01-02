"""Offline cases for lib/scope_wall.py, the wall around a confidential scope's file writes (cr-s4-redo S2 to S6): which
paths its rules reach and which they never do, what `merge` takes and gives back, what `scopes write` puts into each
member's rules file, leaves as it was and says, whose wall it takes down again (S4), what a scope's own list adds (S5),
and the keys beside the wall (S6). Every tree is synthetic, in a scratch folder of the suite's own."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import resource
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

MOD = Path(__file__).resolve().parents[1]
RULES = ".claude/settings.local.json"
LIST = ".regatta/edit-deny"
# the keys beside the wall as probed (probe/edit.py's `keys`), typed out: a key or a value the lib changes fails here
OFF = {"DISABLE_ERROR_REPORTING": "1", "DISABLE_BUG_COMMAND": "1", "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY": "1"}
KEYS = {"remoteControlAtStartup": False}
_scratch = tempfile.TemporaryDirectory(prefix="sw-")
T = Path(_scratch.name).resolve()
unittest.addModuleCleanup(_scratch.cleanup)
for _d in ("u", "cfg/regatta"):
    (T / _d).mkdir(parents=True)
(T / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "REGATTA", "DISPATCH", "GIT_", "XDG_"))}
ENV.update(HOME=str(T / "u"), REGATTA_CONFIG=str(T / "cfg"), GIT_CONFIG_GLOBAL=str(T / "gitconfig"))
os.environ.clear()   # before the core loads: it binds its config dir once, at import
os.environ.update(ENV)
sys.path[:0] = [str(MOD / "lib"), str(MOD.parent / "regatta" / "hooks"), str(MOD.parent / "regatta" / "tests")]
import own_config  # noqa: E402
own_config.own(str(T), "test_scope_wall.py")
import scope_wall  # noqa: E402


def refused(deny, path) -> bool:
    """The CLI's reading of a bare literal `Edit(//path)`: that path and all below it, by real path, without case."""
    low = os.path.realpath(path).casefold() + "/"
    return any(low.startswith(r[len("Edit(/"):-1].casefold() + "/") for r in deny)


# (folder the rule names, file, refused), from the kept probe's matrix.out.txt and edit.out.txt on Claude Code 2.1.358
PROBED = [("bare", "bare/sub/f.txt", True), ("one/a.txt", "one/a.txt", True), ("one/a.txt", "one/b.txt", False),
          ("sp ace", "sp ace/f.txt", True), ("par(en)", "par(en)/f.txt", True), ("MIXED", "mixed/f.txt", True),
          ("plain", "plainer/f.txt", False), ("a)b", "a)b/f.txt", True), ("café", "café/f.txt", True)]


class Fixture:
    """Confidential scope `sealed` (`node`, `group/node2`) beside the open `coding` (`layer`, `app`)."""

    def __init__(self, name: str):
        self.root = T / name
        self.proj = self.root / "projects"
        self.repos = {k: {} for k in ("layer", "app", "node", "group/node2")}
        self.scopes = {"coding": {"file": "layer/coding.code-workspace", "repos": ["layer", "app"]},
                       "sealed": {"file": "node/sealed.code-workspace", "repos": ["node", "group/node2"],
                                  "confidential": True}}
        for key in self.repos:
            self.git(self.root, "init", "-q", str(self.dir(key)))
            self.git(self.proj / key, "commit", "-q", "--allow-empty", "-m", "init")
        self.dir("node/memory")

    def dir(self, rel: str) -> Path:
        (self.proj / rel).mkdir(parents=True, exist_ok=True)
        return self.proj / rel

    def git(self, cwd, *args):
        subprocess.run(["git", "-C", str(cwd), *args], check=True, stdin=subprocess.DEVNULL, timeout=60)

    def deny(self, key="node"):
        return self.wall(key).deny

    def wall(self, key="node"):
        return scope_wall.rules(self.scopes["sealed"], self.repos, self.proj)[key]

    def third(self):
        """A confidential scope of its own, `next`, beside `sealed`."""
        self.repos["third"] = {}
        self.scopes["next"] = {"file": "third/next.code-workspace", "repos": ["third"], "confidential": True}
        self.git(self.root, "init", "-q", str(self.dir("third")))
        self.dir("third/memory")

    def write(self, *args, named=None, torn=None, **env):
        """`scopes write ARGS` under umask 002, the registry named by the config dir's link as on a real host, and by the
        environment too where NAMED is a path. TORN: the registry's text in place of the fixture's."""
        (self.proj / "layer/repos.json").write_text(torn or json.dumps({"repos": self.repos, "scopes": self.scopes}))
        cfg = self.root / "cfg"
        for d in ("regatta", "wharf"):
            (cfg / d).mkdir(parents=True, exist_ok=True)
        (cfg / "regatta/projects").write_text(f"{self.proj}\n")
        link = cfg / "wharf/repos.json"
        if not link.is_symlink():
            link.symlink_to(self.proj / "layer/repos.json")
        env = {**ENV, "REGATTA_CONFIG": str(cfg), **({"CLAUDE_REPOS_JSON": str(named)} if named else {}), **env}
        return subprocess.run([sys.executable, "-B", str(MOD / "bin/scopes"), "write", *args], text=True, timeout=120,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                              umask=0o002)

    def rules(self, key="node") -> Path:
        return self.proj / key / RULES

    def put(self, text, key="node", mode=0o600) -> Path:
        self.dir(f"{key}/.claude")
        self.rules(key).write_text(text)
        self.rules(key).chmod(mode)
        return self.rules(key)

    def list(self, text, key="node", mode=0o600) -> Path:
        path = self.dir(f"{key}/.regatta") / "edit-deny"
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        path.chmod(mode)
        return path

    def hand_over(self, key="node", to="coding"):
        """KEY, a member of `sealed`, is scope TO's from here on."""
        self.scopes["sealed"]["repos"].remove(key)
        self.scopes[to]["repos"].append(key)

    def denies(self, key="node"):
        return json.loads(self.rules(key).read_text())["permissions"]["deny"]

    def status(self, key="node") -> str:
        return subprocess.run(["git", "-C", str(self.proj / key), "status", "--porcelain", "-uall"], check=True, text=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=60).stdout

    def stub(self, case: str) -> str:
        """A PATH whose `git` runs CASE, a shell `case` arm over "<the -C folder>:<all its words>", before the real one."""
        (self.root / "bin").mkdir(exist_ok=True)
        (self.root / "bin/git").write_text(f'#!/bin/sh\ncase "$2:$*" in {case};; esac\nexec \'{shutil.which("git")}\' "$@"\n')
        (self.root / "bin/git").chmod(0o755)
        return f"{self.root / 'bin'}{os.pathsep}{ENV['PATH']}"


def tree(top: Path) -> dict:
    """Every path below TOP, no link followed -> its mode, inode and content: the same only where nothing was touched."""
    out = {}
    for folder, dirs, files in os.walk(top):
        for n in (*dirs, *files):
            p = Path(folder, n)
            st = p.lstat()
            out[str(p)] = (st.st_mode, st.st_ino, os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None)
    return out


def said(r) -> list:
    """The lines about a wall or a rules file: what R9 judges, and S3 adds."""
    return [ln for ln in r.stdout.splitlines() if re.search(r"\bwall\b", ln) or RULES in ln]


class WallTests(unittest.TestCase):
    def setUp(self):
        self.f = Fixture(self.id().rsplit(".", 1)[-1])

    def judge(self, shut=(), open_=(), key="node"):
        deny = self.f.deny(key)
        self.assertEqual([p for p in shut if not refused(deny, self.f.proj / p)], [], "should be refused")
        self.assertEqual([p for p in open_ if refused(deny, self.f.proj / p)], [], "should be open")

    def test_the_model_reads_a_rule_as_the_probe_saw_the_cli_read_it(self):
        for rule, path, want in PROBED:
            self.assertIs(refused([f"Edit(/{self.f.proj / rule})"], self.f.proj / path), want, (rule, path))

    def test_refuses_what_is_not_the_scopes_own(self):
        for d in ("odd name (2)", "group/other", "transcripts/app", "node-longer"):
            self.f.dir(d)
        (self.f.proj / "notes.md").write_text("x\n")
        self.judge(shut=("app/src/a.py", "layer/a", "transcripts/app/t.jsonl", "notes.md", "odd name (2)/a",
                         "group/other/a", "node-longer/a", f"node/{RULES}"))
        self.assertEqual(self.f.wall().skipped, 0)

    def test_passes_every_path_of_the_scopes_own(self):
        for d in ("transcripts/node", "transcripts/node2", "transcripts/app", "trees/open"):
            self.f.dir(d)
        self.f.git(self.f.proj / "node", "worktree", "add", "-q", str(self.f.proj / "trees/mine"), "-b", "x")
        own = ("node/a", "node/.claude/other.json", "group/node2/a", "transcripts/node/t", "transcripts/node2/t",
               "trees/mine/a", "a-new-top-level-folder/a")
        self.judge(shut=("trees/open/a",), open_=(*own, f"group/node2/{RULES}"))
        self.judge(shut=("trees/open/a", f"group/node2/{RULES}"), open_=(*own, f"node/{RULES}"), key="group/node2")

    def tree(self, key: str, rel: str, record: str = "") -> Path:
        """A linked worktree of KEY at REL -> its record in KEY's git dir, RECORD in place of what git wrote there."""
        self.f.git(self.f.proj / key, "worktree", "add", "-q", "--detach", str(self.f.proj / rel))
        found = (self.f.proj / key / ".git/worktrees" / Path(rel).name).resolve()
        if record:
            (found / "gitdir").write_text(record + "\n")
        return found

    def test_a_worktree_is_read_from_the_git_folder_relative_or_moved_aside(self):
        rec, node2 = self.tree("node", "trees/rel", "../../../../trees/rel/.git"), self.f.proj / "group/node2"
        (rec.parent / ".DS_Store").write_text("x")
        (rec.parent / "half").mkdir()
        self.tree("group/node2", "trees/two")
        self.f.dir("trees/open")
        side = self.f.root / "side.git"   # a git dir of its own elsewhere, named by a `.git` file
        self.f.git(node2, "init", "-q", "--separate-git-dir", str(side))
        self.f.git(node2, "worktree", "repair", str(self.f.proj / "trees/two"))
        self.judge(shut=("trees/open/a",), open_=("trees/rel/a", "trees/two/a", "group/node2/a"))

    def test_a_member_that_is_a_linked_worktree_keeps_its_siblings_and_not_the_main_checkout(self):
        # beside a plain repo: the projects folder is the main checkout, and a bare `group/.git` that has none
        for repo, member, other in (("node", "trees/member", "node/a"), (".", "member", "app/a"),
                                    ("group", "group/member", "group/node2/a")):
            with self.subTest(repo):
                self.f = Fixture(f"linked-{len(repo)}")
                if repo == ".":
                    self.f.git(self.f.proj, "init", "-q")
                    self.f.git(self.f.proj, "commit", "-q", "--allow-empty", "-m", "init")
                elif repo == "group":
                    self.f.git(self.f.root, "clone", "-q", "--bare", str(self.f.proj / "node"),
                               str(self.f.proj / "group/.git"))
                self.tree(repo, "trees/sibling")
                self.tree(repo, member)
                self.f.repos[member] = {}
                self.f.scopes["sealed"]["repos"] = [member]
                self.judge(shut=(other, "layer/a"), open_=("trees/sibling/a", f"{member}/a"), key=member)

    def test_a_projects_folder_that_is_a_members_worktree_opens_no_other_repo(self):
        rec = self.tree("node", "../elsewhere")   # git makes no worktree of a folder in use: made aside, then moved in
        (self.f.root / "elsewhere/.git").rename(self.f.proj / ".git")
        (rec / "gitdir").write_text(f"{self.f.proj}/.git\n")
        self.judge(shut=("app/a", "layer/a"), open_=("node/a", "group/node2/a"))

    def test_a_worktree_no_rule_turns_on_costs_no_wall_when_it_does_not_read(self):
        before = self.f.deny()
        for rel in ("../outside", "node/inside"):
            self.tree("node", rel)
            at = self.f.proj / rel / ".git"
            at.unlink()
            at.symlink_to(at)
        self.assertEqual(self.f.deny(), before)

    def test_a_record_whose_folder_is_another_repos_now_opens_nothing(self):
        for name in ("cloned", "plain", "gone", "lent"):
            self.tree("node", f"trees/{name}")
            shutil.rmtree(self.f.proj / "trees" / name)
        self.f.git(self.f.root, "init", "-q", str(self.f.dir("trees/cloned")))
        self.f.dir("trees/plain")
        self.f.git(self.f.proj / "app", "worktree", "add", "-q", "--detach", str(self.f.proj / "trees/lent"))
        self.judge(shut=("trees/cloned/a", "trees/plain/a", "trees/lent/a"))

    def test_a_relative_record_under_a_linked_member_is_read_past_the_link(self):
        (self.f.proj / "group/node2").rename(self.f.proj / "real")
        (self.f.proj / "group/node2").symlink_to(self.f.proj / "real")
        self.tree("real", "trees/two", "../../../../trees/two/.git")
        self.f.dir("group/trees/two")   # where folding the `..` before the link would land
        self.judge(shut=("group/trees/two/a",), open_=("trees/two/a",))

    def test_a_git_folder_that_gives_no_answer_raises(self):
        # a `.git` that is a link to itself stands for one this login may not read: root meets the loop too
        for name, rel, text in (("cut", "node/.git/worktrees/mine/gitdir", "/p/trees/mi"),
                                ("empty", "node/.git/worktrees/mine/gitdir", ""),
                                ("unmounted", "group/node2/.git", f"gitdir: {T}/none.git\n"),
                                ("torn", "group/node2/.git", "torn"), ("loop", "group/node2/.git", None),
                                ("loop member", "group/node2", None), ("loop tree", "trees/mine/.git", None)):
            with self.subTest(name):
                self.f = Fixture(f"fault-{name}")
                self.tree("node", "trees/mine")
                self.f.deny()
                at = self.f.proj / rel
                if at.is_dir():
                    shutil.rmtree(at)
                at.unlink(missing_ok=True)
                at.symlink_to(at) if text is None else at.write_text(text)
                with self.assertRaises((OSError, ValueError)):
                    self.f.deny()

    def test_a_link_and_the_target_of_a_linked_member_get_no_rule(self):
        (self.f.proj / "group/node2").rename(self.f.dir("store") / "real")
        (self.f.proj / "group/node2").symlink_to(self.f.proj / "store/real")
        (self.f.proj / "onto").symlink_to(self.f.proj / "node")
        self.f.dir("store/open")
        self.judge(shut=("store/open/a", "app/a"), open_=("onto/a", "group/node2/a", "store/real/a"))
        self.assertNotIn(f"Edit(/{self.f.proj}/group)", self.f.deny())   # it holds a member by the path as typed
        self.assertEqual(self.f.wall().skipped, 1)   # the link that is a member is the scope's own, not a skip

    def test_a_name_no_rule_spells_or_a_case_twin_is_counted_never_ruled(self):
        # by injection: a Mac's disk holds neither a case twin nor a name that is not UTF-8
        odd = ("st*r", "q?m", "br[x]", "back\\slash", "trail ", "nb\u00a0", "c1\x85x", "Icon\r", "bad\udcff", "NODE", "Group")
        entries = [mock.Mock(**{"is_symlink.return_value": False, "is_dir.return_value": n == "group"})
                   for n in (*odd, "app", "group", "node")]
        for e, n in zip(entries, (*odd, "app", "group", "node")):
            e.name = n
        real = os.scandir

        class Listing:   # an object, not a function: Python 3.9's pathlib would bind one as a method
            def __call__(self, folder):
                if Path(folder) != T / "x/projects":
                    return real(folder)
                cm = mock.MagicMock()
                cm.__enter__.return_value = entries
                return cm
        self.f.root.rename(T / "x")
        self.f.root, self.f.proj = T / "x", T / "x/projects"
        with mock.patch.object(os, "scandir", Listing()):
            wall = self.f.wall()
        self.assertEqual(wall.deny, [f"Edit(/{self.f.proj}/app)", f"Edit(/{self.f.proj}/node/{RULES})"])
        self.assertEqual(wall.skipped, len(odd))
        self.assertFalse(scope_wall.spellable("/p/trail /a"))

    def test_a_projects_folder_behind_a_link_or_that_no_rule_spells(self):
        real = self.f.deny()
        self.f.proj.rename(self.f.root / "pro[j]")
        self.f.proj.symlink_to(self.f.root / "pro[j]")
        self.assertEqual(self.f.wall()[1:], ([], 4))   # app, group, layer and the rules file itself
        self.f.proj.unlink()
        (self.f.root / "pro[j]").rename(self.f.root / "real")
        self.f.proj.symlink_to(self.f.root / "real")
        self.assertEqual(self.f.deny(), [r.replace("/projects/", "/real/") for r in real])

    def test_the_writers_environment_moves_no_rule(self):
        before = self.f.deny()
        with mock.patch.dict(os.environ, {"TMPDIR": str(self.f.proj), "CLAUDE_CONFIG_DIR": "/x", "PATH": "/none"}):
            self.assertEqual(self.f.deny(), before)

    def test_merge_takes_the_walls_entries_and_leaves_the_rest(self):
        doc = {"model": "x", "permissions": {"allow": ["Bash(ls:*)"], "deny": ["Edit(//old/a)", "Edit(/rel)", "Read(//b)",
                                                                              7]}, "env": {"A": "1"}}
        was, rules = json.dumps(doc), ["Edit(//p/a)", "Edit(//p/b)"]
        out = scope_wall.merge(doc, rules)
        self.assertEqual(out, {"model": "x", "permissions": {"allow": ["Bash(ls:*)"], "deny": [
            "Edit(/rel)", "Read(//b)", 7, *rules]}, "env": {"A": "1", **OFF}, **KEYS})
        self.assertEqual(json.dumps(doc), was, "the caller's own document stays as it was")
        self.assertEqual(scope_wall.merge(out, rules), out)
        self.assertEqual(json.dumps(scope_wall.merge({}, rules), sort_keys=True),
                         json.dumps({"permissions": {"deny": rules}, "env": OFF, **KEYS}, sort_keys=True))
        for bad in ([1], {"permissions": None}, {"permissions": {"deny": "Bash"}}, {"env": None}, {"env": ["A=1"]},
                    {"remoteControlAtStartup": 0}, {"remoteControlAtStartup": "false"}, {"remoteControlAtStartup": None}):
            with self.assertRaises(ValueError):
                scope_wall.merge(bad, rules)

    def test_a_dry_run_names_the_member_and_counts_alone(self):
        self.f.dir("quiet-neighbour")
        (self.f.proj / "linked").symlink_to(self.f.proj / "app")
        (self.f.proj / "group/linked").symlink_to(self.f.proj / "app")
        self.f.repos["gone"] = {}
        self.f.scopes["sealed"]["repos"].append("gone")
        self.f.dir("group/node2/.claude")   # one member with the folder, one without
        r = self.f.write("--dry-run")
        before = tree(self.f.proj)
        self.assertEqual(self.f.write("--dry-run").stdout, r.stdout)
        self.assertEqual(tree(self.f.proj), before, "a dry run makes nothing")
        self.assertEqual(r.returncode, 0, r.stdout)
        skipped = "wall: 2 skipped, so open: links, case twins or names no rule spells"
        self.assertEqual(said(r), [
            f"would write node/{RULES}: 4 rules", f"⚠ node: {skipped}",   # app, layer, quiet-neighbour, itself
            f"would write group/node2/{RULES}: 4 rules", f"⚠ group/node2: {skipped}", "  gone: wall: no checkout here"])
        self.assertNotIn("quiet-neighbour", r.stdout)
        self.assertNotIn("linked", r.stdout)
        self.assertEqual(said(self.f.write("--dry-run", "--from", str(self.f.proj / "node"))), said(r))
        for args in (("--dry-run", "--from", str(self.f.proj / "app")), ("--from", str(self.f.proj / "app"))):
            self.assertEqual(said(self.f.write(*args)), [], "an outside session")
        self.assertFalse(self.f.rules().exists())
        r = self.f.write()   # the member that is not here costs the others nothing, and a real run no line
        self.assertEqual(said(r), [ln.replace("would write", "wrote") for ln in said(r) if "gone" not in ln])
        self.assertEqual(len(said(r)), 4, r.stdout)
        self.assertEqual(said(self.f.write()), [f"⚠ node: {skipped}", f"⚠ group/node2: {skipped}"], "said while it stands")
        self.assertEqual(said(self.f.write("--dry-run"))[:2], ["  node: wall: 4 rules — current", f"⚠ node: {skipped}"])

    def test_a_folder_that_does_not_list_costs_its_own_scope_alone(self):
        self.f.third()
        was = self.f.put('{"permissions": {"deny": ["Edit(//old)"]}}').read_bytes()
        (self.f.proj / "node/.git/worktrees/w/gitdir").mkdir(parents=True)   # reads as an error for root too
        for args in (("--dry-run",), ()):
            r = self.f.write(*args)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn(f"{'would write' if args else 'wrote'} third/{RULES}: 5 rules", said(r))   # app, group, layer, node, itself
            self.assertIn("✗ node/sealed.code-workspace: its wall does not compute (IsADirectoryError)", r.stdout)
            self.assertNotIn("Traceback", r.stdout)
            self.assertNotIn("worktrees", r.stdout)
        self.assertEqual(self.f.rules().read_bytes(), was)
        self.assertFalse(self.f.rules("group/node2").exists())
        self.assertEqual(self.f.denies("third")[-1], f"Edit(/{self.f.rules('third')})")

    def test_a_write_walls_each_member_out_of_gits_sight_and_a_second_says_nothing(self):
        self.f.dir("app/.claude")
        r = self.f.write("--from", str(self.f.proj / "node"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(said(r), [f"wrote node/{RULES}: 3 rules", f"wrote group/node2/{RULES}: 3 rules"])
        for key in ("node", "group/node2"):
            self.assertEqual(self.f.denies(key), self.f.deny(key))
            self.assertEqual(stat.S_IMODE(self.f.rules(key).stat().st_mode), 0o600)
            self.assertEqual(self.f.status(key), "")
            Path(f"{self.f.rules(key)}.tmp").write_text("a killed run's")
            self.assertEqual(self.f.status(key), "", "nor the temp file a killed run left")
        self.assertFalse(self.f.rules("app").exists())
        before = tree(self.f.proj)
        self.assertEqual(self.f.write("--from", str(self.f.proj / "node")).stdout, "✓ 2 scope files current\n")
        after = tree(self.f.proj)
        self.assertEqual(after, before)

    def test_an_owners_file_keeps_its_mode_and_entries_and_what_the_wall_replaces_is_counted(self):
        self.f.put(json.dumps({"model": "é", "permissions": {"allow": ["Bash(ls:*)"], "deny": [
            "Edit(//x/a)", "Read(//b)", "Edit(//x/b)"]}}), mode=0o644)
        dry, r = self.f.write("--dry-run"), self.f.write()
        typed = "⚠ node: wall: 2 Edit(//…) denies it did not write are replaced"
        for said_ in (said(dry), said(r)):
            self.assertIn(typed, said_)
        self.assertEqual(json.loads(self.f.rules().read_text()), {"model": "é", "permissions": {
            "allow": ["Bash(ls:*)"], "deny": ["Read(//b)", *self.f.deny()]}, "env": OFF, **KEYS})
        self.assertEqual(stat.S_IMODE(self.f.rules().stat().st_mode), 0o644)
        self.f.dir("newcomer")
        self.assertEqual(said(self.f.write()), [f"wrote node/{RULES}: 4 rules", f"wrote group/node2/{RULES}: 4 rules"])

    def test_no_rules_file_is_touched_where_the_environment_names_another_registry(self):
        self.f.put('{"permissions": {"deny": ["Edit(//old)"]}}')
        before = tree(self.f.proj / "node/.claude")
        copy = self.f.proj / "layer/copy.json"
        copy.write_text(json.dumps({"repos": self.f.repos, "scopes": self.f.scopes}))
        for args in ((), ("--dry-run",)):
            self.assertEqual(said(self.f.write(*args, named=copy)),
                             ["⚠ no wall is written: CLAUDE_REPOS_JSON names another registry than the configured one"])
        self.assertEqual(said(self.f.write("--from", str(self.f.proj / "app"), named=copy)), [], "an outside session")
        self.assertEqual(tree(self.f.proj / "node/.claude"), before)
        self.assertFalse((self.f.proj / "group/node2/.claude").exists())
        self.f.write(named=self.f.proj / "layer/repos.json")   # the configured one, by the path its link leads to
        self.assertEqual(self.f.denies(), self.f.deny())

    def test_a_deny_added_by_hand_beside_the_wall_is_counted_as_it_goes(self):
        self.f.write()
        doc = json.loads(self.f.rules().read_text())
        gone = f"Edit(/{self.f.proj}/removed)"   # the wall's own, on an entry that is there no more
        doc["permissions"]["deny"] += ["Edit(//elsewhere/a)", "Edit(//elsewhere/b/**)", gone]
        self.f.rules().write_text(json.dumps(doc))
        typed = f"⚠ node: wall: 2 Edit(//…) denies outside the projects folder taken out: no line of node/{LIST} gives them"
        for args in (("--dry-run",), ()):
            self.assertIn(typed, said(self.f.write(*args)))
        self.assertEqual(self.f.denies(), self.f.deny())
        self.f.rules().write_text(json.dumps(doc).replace(str(self.f.proj), "/before/projects"))   # moved since, all of it
        self.assertIn(typed, said(self.f.write()))

    def test_a_persons_deny_inside_the_member_stands_through_write_and_take_down(self):
        root = self.f.proj / "node"
        mine = [f"Edit(/{root}/prod.env)", f"Edit(/{root}/keys/**)", f"Edit(/{self.f.proj}/NODE/other.env)",
                f"Edit(/{root}/sub/{RULES})"]
        # a longer name, the root itself (an old wall's, had this checkout another name then) and the mark in another case
        theirs = [f"Edit(/{self.f.proj}/node-longer/a)", f"Edit(/{root})", f"Edit(/{self.f.proj}/NODE/{RULES})"]
        self.f.put(json.dumps({"permissions": {"deny": [mine[0], "Read(//b)", *mine[1:]]}}))
        for args, did in ((("--dry-run",), "would write"), ((), "wrote")):   # no wall yet: nothing it did not write goes
            self.assertEqual(said(self.f.write(*args))[0:2], [f"{did} {k}/{RULES}: 3 rules" for k in ("node", "group/node2")])
        self.assertEqual(self.f.denies(), [*mine, "Read(//b)", *self.f.deny()])
        doc = json.loads(self.f.rules().read_text())
        doc["permissions"]["deny"] = ["Read(//b)", *self.f.deny(), *theirs, *mine]   # typed beside a wall that stands
        self.f.rules().write_text(json.dumps(doc))
        self.assertEqual(said(self.f.write()), [f"wrote node/{RULES}: 3 rules"])
        self.assertEqual(self.f.denies(), [*mine, "Read(//b)", *self.f.deny()])
        before = tree(self.f.proj)
        self.assertEqual(self.f.write().stdout, "✓ 2 scope files current\n")
        self.assertEqual(tree(self.f.proj), before)
        self.f.scopes["sealed"]["confidential"] = False
        self.assertIn("⚠ node: wall taken down, 3 Edit(//…) denies: no confidential scope takes it any more", said(self.f.write()))
        self.assertEqual(json.loads(self.f.rules().read_text()), {"permissions": {"deny": [*mine, "Read(//b)"]}, "env": {}})
        before = tree(self.f.proj)
        self.assertEqual(self.f.write().stdout, "✓ 2 scope files current\n")
        self.assertEqual(tree(self.f.proj), before)

    def moved(self, key, to, scope="sealed"):
        """KEY, a walled member, moved to TO, a folder its old wall has rules below; SCOPE takes it there."""
        self.f = Fixture(f"moved-{to}-{scope}")
        self.f.git(self.f.proj / "node", "worktree", "add", "-q", "--detach", str(self.f.proj / "app/wt/w"))
        for rel in ("app/src", "group/other"):
            self.f.dir(rel)
        self.f.write()
        self.assertTrue([r for r in self.f.denies(key) if r.startswith(f"Edit(/{self.f.proj}/{to}/")], "it has rules there")
        (self.f.proj / key).rename(self.f.root / "aside")
        (self.f.proj / to).rename(self.f.root / "old")
        (self.f.root / "aside").rename(self.f.proj / to)
        self.f.repos = {k: {} for k in self.f.repos if k not in (key, to)}
        self.f.repos[to] = {}
        for sc in self.f.scopes.values():
            sc["repos"] = [k for k in sc["repos"] if k not in (key, to)]
        self.f.scopes[scope]["repos"].append(to)
        self.f.scopes["sealed"]["file"] = f"{self.f.scopes['sealed']['repos'][0]}/sealed.code-workspace"

    def test_a_moved_members_old_wall_is_no_persons(self):
        for key, to in (("node", "app"), ("group/node2", "group")):
            with self.subTest(to):
                self.moved(key, to)
                self.assertEqual(self.f.write().returncode, 0)
                self.assertEqual(self.f.denies(to), self.f.deny(to))
                doc, mine = json.loads(self.f.rules(to).read_text()), f"Edit(/{self.f.proj}/{to}/prod.env)"
                doc["permissions"]["deny"].append(mine)   # the wall is this checkout's own again
                self.f.rules(to).write_text(json.dumps(doc))
                self.f.write()
                self.assertEqual(self.f.denies(to), [mine, *self.f.deny(to)])
                self.assertEqual(self.f.write().stdout, "✓ 2 scope files current\n")

    def test_a_checkout_moved_onto_its_old_walls_rules_as_it_left_is_said(self):
        for key, to in (("node", "app"), ("group/node2", "group")):
            with self.subTest(to):
                self.moved(key, to, "coding")
                was = self.f.rules(to).read_bytes()
                self.assertIn(f"⚠ {to}: wall: {len(self.f.denies(to))} {self.STRAY}", said(self.f.write()))
                self.assertEqual(self.f.rules(to).read_bytes(), was)

    def test_a_persons_deny_inside_a_member_no_rule_could_mark_stands(self):
        key = "sl\\ash"   # its wall bears no mark, and none ever has a rule below such a name
        self.f.repos[key] = {}
        self.f.git(self.f.root, "init", "-q", str(self.f.dir(key)))
        self.f.scopes["sealed"]["repos"].append(key)
        mine = f"Edit(/{self.f.proj}/{key}/prod.env)"
        self.f.put(json.dumps({"permissions": {"deny": [mine]}}), key)
        self.f.write()
        self.assertEqual(self.f.denies(key), [mine, *self.f.deny(key)])
        before = tree(self.f.proj / key)
        self.f.write()
        self.assertEqual(tree(self.f.proj / key), before)

    def test_the_wall_writes_nothing_below_a_members_root_but_its_mark(self):
        # what a rule kept there leans on: worktrees, a member and a plain repo inside it, and listed paths, by a link too
        for rel in ("node/deep/w", "trees/w"):
            self.f.git(self.f.proj / "node", "worktree", "add", "-q", "--detach", str(self.f.proj / rel))
        for rel in ("node/inner", "node/plain"):
            self.f.git(self.f.root, "init", "-q", str(self.f.dir(rel)))
        self.f.repos["node/inner"] = {}
        self.f.scopes["sealed"]["repos"].append("node/inner")
        far = self.far("vault")
        (far / "in").symlink_to(self.f.proj / "node/plain")
        self.f.list("\n".join(map(str, (self.f.proj / "node/plain", self.f.proj / "NODE/none", far / "in", far / "vault"))))
        self.assertEqual(self.f.write().returncode, 0)
        for key in ("node", "group/node2", "node/inner"):
            deny, top = self.f.denies(key), f"{self.f.proj}/{key}/".casefold()
            self.assertIn(f"Edit(/{far}/vault)", deny)
            self.assertEqual([r for r in deny if r[len("Edit(/"):].casefold().startswith(top)], [f"Edit(/{self.f.rules(key)})"])

    def test_a_fresh_host_settles_in_one_run_its_workspace_files_first(self):
        self.f.scopes["coding"]["file"] = "coding.code-workspace"   # an entry of the projects folder the run makes itself
        r = self.f.write()
        self.assertIn(f"Edit(/{self.f.proj}/coding.code-workspace)", self.f.denies())
        lines = r.stdout.splitlines()
        self.assertLess(lines.index("wrote coding.code-workspace"), lines.index(f"wrote node/{RULES}: 4 rules"))
        self.assertEqual(self.f.write().stdout, "✓ 2 scope files current\n")

    def test_a_hooks_git_dir_names_no_other_repo_for_a_member(self):
        for name in ("app", "../hooked"):
            with self.subTest(name):
                self.f = Fixture(f"hook-{Path(name).name}")
                other = (self.f.proj / name).resolve()
                self.f.git(self.f.root, "init", "-q", str(other))
                before = (other / ".git/info/exclude").read_text()
                r = self.f.write(GIT_DIR=str(other / ".git"))
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertEqual((other / ".git/info/exclude").read_text(), before)
                for key in ("node", "group/node2"):
                    self.assertEqual(self.f.denies(key), self.f.deny(key))
                    self.assertEqual(self.f.status(key), "")

    def fault(self, name, why, make, dry_too=True, **env):
        """MAKE breaks member `node`: a ✗ with WHY, its files as they were, and the other member and scope written."""
        with self.subTest(name):
            self.f = Fixture(f"broken-{name}")
            self.f.third()
            env = {k: v(self.f) for k, v in env.items()}
            make(self.f)
            (self.f.proj / "node/sealed.code-workspace").write_text("{}")
            exclude = self.f.proj / "node/.git/info/exclude"
            exclude.write_text("/sealed.code-workspace\n")
            before = tree(self.f.proj / "node/.claude"), tree(self.f.proj / "app"), exclude.read_text()
            want = [f"✗ node: wall not written: {why}"]
            if dry_too:
                r = self.f.write("--dry-run", **env)
                self.assertEqual([ln for ln in said(r) if " node" in ln], want, r.stdout)
            r = self.f.write(**env)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertEqual([ln for ln in said(r) if " node" in ln], want, r.stdout)
            self.assertNotIn("Traceback", r.stdout)
            after = tree(self.f.proj / "node/.claude"), tree(self.f.proj / "app"), exclude.read_text()
            self.assertEqual(after[:2], before[:2])
            if "JSON" not in why:   # one that does not read is still a file to keep out of git
                self.assertEqual(after[2], before[2])
            for key in ("group/node2", "third"):
                self.assertEqual(self.f.denies(key)[-1], f"Edit(/{self.f.rules(key)})")
            self.assertFalse(re.search(r"\b(app|layer)\b", "\n".join(said(r))), r.stdout)

    def test_one_members_fault_is_its_own(self):
        shape = "its rules file is no JSON of a shape Claude Code reads"
        for name, text in (("torn", b'{"permissions": '), ("wrong type", b'{"permissions": {"deny": "Bash"}}'),
                           ("env of a wrong type", b'{"env": null}'),
                           ("switch of a wrong type", b'{"remoteControlAtStartup": "false"}')):
            self.fault(name, shape, lambda f, text=text: f.put("").write_bytes(text))
        for text in (b"[1]", b"{} // x", b'{"a": 1e999}', b'{"a": NaN}', b'{"a": "\xff"}', b"\xef\xbb\xbf{}"):
            path = self.f.put("")
            path.write_bytes(text)
            with self.subTest(text), self.assertRaisesRegex(scope_wall.Fault, shape):
                self.sync()
            self.assertEqual(path.read_bytes(), text)
        for text in ("", " \n"):   # an empty file holds nothing to lose
            path = self.f.put(text)
            with self.subTest(text):
                self.assertEqual(self.sync(), ("wrote", 0))
                self.assertEqual(self.f.denies(), ["Edit(//x)"])

        def other_case(f):   # by plumbing: a Mac's disk takes both spellings for one folder
            blob = subprocess.run(["git", "-C", str(f.proj / "node"), "hash-object", "-w", "--stdin"], input=b"{}", check=True,
                                  stdout=subprocess.PIPE, timeout=60).stdout.decode().strip()
            f.git(f.proj / "node", "update-index", "--add", "--cacheinfo", f"100644,{blob},.Claude/settings.local.json")
        self.fault("tracked in another case", "its rules file or the .tmp beside it is tracked in git", other_case)
        self.fault("a repo of its own", ".claude is a repository of its own", lambda f: (
            f.put("{}"), f.git(f.root, "init", "-q", str(f.proj / "node/.claude"))))

        def track(f, rel=RULES):
            f.put("{}")
            (f.proj / "node" / rel).write_text("{}")
            f.git(f.proj / "node", "add", "-f", rel)
        self.fault("tracked", "its rules file or the .tmp beside it is tracked in git", track)
        self.fault("tracked and gone", "its rules file or the .tmp beside it is tracked in git", lambda f: (track(f), shutil.rmtree(f.proj / "node/.claude")))
        self.fault("tracked temp", "its rules file or the .tmp beside it is tracked in git", lambda f: track(f, f"{RULES}.tmp"))

    def test_a_link_in_the_way_is_neither_followed_nor_replaced(self):
        def link(f, to):
            f.dir("node/.claude")
            f.rules().symlink_to(to)
        self.fault("linked file", "its rules file is a link or no plain file", lambda f: (
            f.put("{}", "app"), link(f, f.rules("app"))))
        self.fault("dangling link", "its rules file is a link or no plain file", lambda f: link(f, f.proj / "app/none"))
        self.fault("folder", "its rules file is a link or no plain file", lambda f: f.dir(f"node/{RULES}"))
        self.fault("linked folder", ".claude leads out of the checkout", lambda f: (
            f.put("{}", "app"), (f.proj / "node/.claude").symlink_to(f.proj / "app/.claude")))
        self.fault("dangling folder", ".claude is no folder", lambda f: (f.proj / "node/.claude").symlink_to("none"))

    def test_a_git_that_gives_no_answer_or_still_sees_the_file_stops_the_write(self):
        silent = "git gave no answer"
        self.fault("exit 128", silent, lambda f: None, PATH=lambda f: f.stub("*/node:*.local.json*) exit 128"))
        self.fault("asleep", silent, lambda f: None, dry_too=False,   # one wait of 10 s
                   PATH=lambda f: f.stub("*/node:*.local.json*) exec sleep 60"))
        self.fault("half an answer", silent, lambda f: None, PATH=lambda f: f.stub("*/node:*--stdin*) exit 128"))
        self.fault("an empty answer", silent, lambda f: None, PATH=lambda f: f.stub("*/node:*--stdin*) exit 0"))
        seen = "a .gitignore un-ignores its rules file or the .tmp beside it"
        self.fault("un-ignored", seen, lambda f: (f.proj / "node/.gitignore").write_text(f"!{RULES}\n"))
        self.fault("temp un-ignored", seen, lambda f: (f.dir("node/.claude") / ".gitignore").write_text(
            "settings*\n!settings.local.json.tmp\n"))

    def test_an_exclude_that_does_not_take_stops_the_write(self):
        excluded = "git would still see its rules file or the .tmp beside it after .git/info/exclude"
        for name, line in (("nothing", None), ("a warning", "⚠ it is there"), ("a claim", "excluded /x")):
            for dry in (True, False):
                with self.subTest(name, dry=dry), self.assertRaisesRegex(scope_wall.Fault, excluded):
                    scope_wall.sync(str(self.f.proj / "node"), ["Edit(//x)"], dry, lambda *a, line=line: line, str(self.f.proj))
        self.assertFalse((self.f.proj / "node/.claude").exists())

    def test_a_global_ignore_that_un_ignores_it_loses_to_the_exclude(self):
        (T / "u/.gitconfig").write_text(f"[core]\n\texcludesFile = {self.f.root}/.gitignore\n")
        self.addCleanup((T / "u/.gitconfig").unlink)
        (self.f.root / ".gitignore").write_text(f"!{RULES}\n")
        for args in (("--dry-run",), ()):
            r = self.f.write(*args)
            self.assertEqual((r.returncode, len(said(r))), (0, 2), r.stdout)
        self.assertEqual(self.f.status(), "")

    def sync(self, deny=("Edit(//x)",), dry=False):
        """scope_wall.sync on `node`, whose .git/info/exclude names both files already."""
        node = self.f.proj / "node"
        (node / ".git/info/exclude").write_text(f"/{RULES}\n/{RULES}.tmp\n")
        return scope_wall.sync(str(node), list(deny), dry, lambda *a: self.fail("nothing to exclude"), str(self.f.proj))[:2]

    def test_each_git_call_is_bounded_and_asks_the_member_itself(self):
        self.assertEqual(scope_wall.GIT_WAIT, 10)
        for word in ("ls-files", "check-ignore"):
            with mock.patch.dict(os.environ, {"PATH": self.f.stub(f"*{word}*) exec sleep 60")}), \
                    mock.patch.object(scope_wall, "GIT_WAIT", 1), self.assertRaisesRegex(scope_wall.Fault, "no answer"):
                start = time.monotonic()
                self.sync()
            self.assertLess(time.monotonic() - start, 30)
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.f.proj / "app/.git"), "GIT_WORK_TREE": str(self.f.proj)}):
            self.assertEqual(self.sync(), ("wrote", 0))   # `app` ignores nothing: its answer would have stopped this
        self.f.git(self.f.proj, "init", "-q")   # the projects folder is a repo too, and the member's own .git is torn
        shutil.rmtree(self.f.proj / "node/.git")
        (self.f.proj / "node/.git/info").mkdir(parents=True)
        with self.assertRaisesRegex(scope_wall.Fault, "no answer"):
            self.sync(("Edit(//y)",))
        self.assertEqual(self.f.denies(), ["Edit(//x)"])

    def test_what_is_saved_during_the_write_is_kept(self):
        real, path, saves = scope_wall.merge, self.f.put("{}"), []

        def merge(doc, deny):
            out = real(doc, deny)
            if len(saves) < most:
                saves.append(1)
                path.write_text(json.dumps({"saved": len(saves)}))
            return out
        with mock.patch.object(scope_wall, "merge", merge):
            most = 1
            self.assertEqual(self.sync(), ("wrote", 0))
            self.assertEqual(json.loads(path.read_text()), {"saved": 1, "permissions": {"deny": ["Edit(//x)"]}, "env": OFF, **KEYS})
            path.write_text("{}")
            most, saves[:] = 2, []
            self.assertEqual(self.sync(), ("left", 0))
        self.assertEqual(json.loads(path.read_text()), {"saved": 2})
        self.assertEqual(os.listdir(path.parent), [path.name])

    def test_a_write_that_fails_leaves_the_file_whole(self):
        for text in ("{}", None):
            with self.subTest(text):
                path = self.f.put("{}")
                if text is None:
                    path.unlink()
                before = tree(path.parent)
                soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
                resource.setrlimit(resource.RLIMIT_FSIZE, (200, hard))   # a full disk's stand-in; git's exclude fits
                try:
                    with self.assertRaises(OSError):
                        self.sync(["Edit(//%s)" % ("x" * 400)])
                finally:
                    resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
                self.assertEqual(tree(path.parent), before)

    def test_a_killed_runs_temp_file_is_taken_and_a_link_there_never_followed(self):
        path, other = self.f.put("{}"), self.f.put("{}", "app")
        tmp = Path(f"{path}.tmp")
        tmp.write_text("x")
        tmp.chmod(0o666)
        self.assertEqual(self.sync(), ("wrote", 0))
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        tmp.symlink_to(other)
        self.assertEqual(self.sync(["Edit(//y)"]), ("wrote", 1))
        self.assertEqual((other.read_text(), os.listdir(path.parent)), ("{}", [path.name]))
        self.assertFalse(path.is_symlink())

    # opening a scope, or a repo that leaves one (S4)

    def test_an_opened_scope_loses_its_walls_and_keeps_the_rest(self):
        self.f.put(json.dumps({"model": "é", "permissions": {"allow": ["Bash(ls:*)", "Edit(//x/a)"], "deny": ["Read(//b)", 7]},
                               "env": {"A": "1"}}), mode=0o644)
        was = json.loads(self.f.rules().read_text())
        self.f.write()
        self.f.rules().write_text(self.f.rules().read_text().replace('"Read(//b)"', '"Read(//b)", "Edit(//typed)"'))
        self.f.scopes["sealed"]["confidential"] = False
        before = tree(self.f.proj)
        dry = self.f.write("--dry-run")
        self.assertEqual({k: v for k, v in tree(self.f.proj).items() if not k.endswith("repos.json")},
                         {k: v for k, v in before.items() if not k.endswith("repos.json")}, "a dry run makes nothing")
        r = self.f.write()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(said(r), [f"⚠ {key}: wall taken down, {n} Edit(//…) denies: no confidential scope takes it any more"
                                   for key, n in (("node", 4), ("group/node2", 3))])
        self.assertEqual([ln.replace("would be taken", "taken") for ln in said(dry)], said(r))
        self.assertEqual(json.loads(self.f.rules().read_text()), was)
        self.assertEqual(stat.S_IMODE(self.f.rules().stat().st_mode), 0o644)
        self.assertEqual(self.f.denies("group/node2"), [])
        self.assertEqual(self.f.status("group/node2"), "", "git still does not see it")
        before = tree(self.f.proj)
        self.assertEqual(self.f.write().stdout, "✓ 2 scope files current\n")
        self.assertEqual(tree(self.f.proj), before)

    def test_a_checkout_no_scope_takes_any_more_is_opened(self):
        self.f.write()
        self.f.hand_over("group/node2")
        self.f.git(self.f.proj / "group/node2", "worktree", "add", "-q", "--detach", str(self.f.root / "aside"))
        was = self.f.rules("group/node2").read_bytes()
        for key in ("node", "app", "group"):   # a session's own run stays with its own checkout
            r = self.f.write("--from", str(self.f.proj / key), GIT_DIR=str(self.f.proj / "group/node2/.git"))
            self.assertNotIn("taken down", r.stdout, key)
            self.assertEqual(self.f.rules("group/node2").read_bytes(), was, key)
        r = self.f.write("--from", str(self.f.root / "aside"))   # a worktree of its own, wherever it lies
        self.assertEqual(said(r), ["⚠ group/node2: wall taken down, 3 Edit(//…) denies: no confidential scope takes it any more"])
        self.assertEqual(self.f.denies("group/node2"), [])
        self.assertEqual(self.f.denies()[-1], f"Edit(/{self.f.rules()})")

    def test_a_file_without_the_mark_is_no_wall(self):
        self.f.put('{"permissions": {"deny": ["Edit(//typed)"]}}', "app")
        self.f.put("", "layer")
        for key in ("linked", "folder"):
            self.f.repos[key] = {}
            self.f.scopes["coding"]["repos"].append(key)
            self.f.git(self.f.root, "init", "-q", str(self.f.dir(key)))
        self.f.dir(f"folder/{RULES}")
        (self.f.proj / "linked/.claude").symlink_to(self.f.proj / "app/.claude")   # an owner's own link is no fault
        before = [tree(self.f.proj / key) for key in ("app", "linked", "folder")]
        for args in ((), ("--dry-run",), ("--from", str(self.f.proj / "app"))):
            r = self.f.write(*args)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertFalse(re.search("app|layer|linked|folder", "\n".join(said(r))), r.stdout)
        self.assertEqual([tree(self.f.proj / key) for key in ("app", "linked", "folder")], before)

    def test_a_checkout_that_moved_is_opened_too(self):
        self.f.write()
        self.f.proj.rename(self.f.root / "elsewhere")
        self.f.proj = self.f.root / "elsewhere"
        (self.f.root / "cfg/wharf/repos.json").unlink()
        self.f.scopes["sealed"]["confidential"] = False
        self.f.write()
        self.assertEqual((self.f.denies(), self.f.denies("group/node2")), ([], []))

    def test_a_repo_between_two_confidential_scopes_is_rewritten_never_stripped(self):
        self.f.third()
        self.f.repos["alias"] = {}   # the same checkout by a second, open name
        self.f.scopes["coding"]["repos"].append("alias")
        (self.f.proj / "alias").symlink_to(self.f.proj / "group/node2")
        self.f.write()
        self.f.hand_over("group/node2", "next")
        for args in (("--from", str(self.f.proj / "node")), ("--from", str(self.f.proj / "group/node2")), ()):
            r = self.f.write(*args)
            self.assertNotIn("taken down", r.stdout)
            self.assertEqual(self.f.denies("group/node2")[-1], f"Edit(/{self.f.rules('group/node2')})")
        self.assertIn(f"Edit(/{self.f.proj}/node)", self.f.denies("group/node2"))
        self.assertIn(f"Edit(/{self.f.proj}/third)", self.f.denies())

    def test_a_branchs_registry_takes_no_live_wall_down(self):
        self.f.write()
        before = tree(self.f.proj / "node/.claude"), tree(self.f.proj / "group/node2/.claude")
        copy = self.f.proj / "layer/copy.json"
        lacks = json.loads(json.dumps(self.f.scopes))
        del lacks["sealed"]["confidential"]
        copy.write_text(json.dumps({"repos": self.f.repos, "scopes": lacks}))
        for args in ((), ("--dry-run",), ("--from", str(self.f.proj / "node"))):
            self.assertEqual(said(self.f.write(*args, named=copy)), [])
        self.assertEqual((tree(self.f.proj / "node/.claude"), tree(self.f.proj / "group/node2/.claude")), before)

    def test_a_registry_that_does_not_read_takes_nothing_down(self):
        self.f.write()
        before = tree(self.f.proj / "node/.claude")
        no_scope = {"repos": self.f.repos, "scopes": {"coding": self.f.scopes["coding"]}}
        for torn in ('{"repos": {"node": {}}, "sco', json.dumps(no_scope), json.dumps({"repos": self.f.repos})):
            for args in ((), ("--from", str(self.f.proj / "node"))):
                r = self.f.write(*args, torn=torn)
                self.assertEqual((r.returncode, "taken down" in r.stdout), (1, False), r.stdout)
        self.assertEqual(tree(self.f.proj / "node/.claude"), before)

    def test_a_wall_that_does_not_come_down_costs_no_other(self):
        def torn(f):
            f.rules().write_bytes(f.rules().read_bytes()[:-9])

        def track(f):
            f.git(f.proj / "node", "add", "-f", RULES)

        def link(f):
            (f.proj / "node/.claude").rename(f.root / "aside")
            (f.proj / "node/.claude").symlink_to(f.root / "aside")
        for i, (make, why, env) in enumerate((
                (torn, "its rules file is no JSON of a shape Claude Code reads", None),
                (track, "its rules file or the .tmp beside it is tracked in git", None),
                (link, ".claude leads out of the checkout", None),
                (lambda f: None, "git gave no answer", "*/node:*--stdin*) exit 128"))):
            with self.subTest(why):
                self.f = Fixture(f"stays-{i}")
                self.f.write()
                self.f.scopes["sealed"]["confidential"] = False
                self.f.third()
                make(self.f)
                before = tuple(self.f.rules().lstat())[:7], self.f.rules().lstat().st_mtime_ns
                env = {"PATH": self.f.stub(env)} if env else {}
                for args in (("--dry-run",), ()):
                    r = self.f.write(*args, **env)
                    self.assertEqual(r.returncode, 1, r.stdout)
                    self.assertEqual([ln for ln in said(r) if " node" in ln], [f"✗ node: wall not taken down: {why}"], r.stdout)
                self.assertEqual((tuple(self.f.rules().lstat())[:7], self.f.rules().lstat().st_mtime_ns), before)
                self.assertEqual(self.f.denies("group/node2"), [])
                self.assertEqual(self.f.denies("third")[-1], f"Edit(/{self.f.rules('third')})")

    STRAY = ("Edit(//…) denies there bear no mark of this checkout (it was renamed, or no rule spells its folder): "
             "remove the wall's by hand, and the keys beside them")

    def test_a_wall_no_rule_could_mark_is_left_and_said(self):
        self.f.repos["sl\\ash"] = {}
        self.f.git(self.f.root, "init", "-q", str(self.f.dir("sl\\ash")))
        self.f.scopes["sealed"]["repos"].append("sl\\ash")
        self.f.write()
        was = self.f.denies("sl\\ash")
        self.f.hand_over("sl\\ash")
        r = self.f.write()
        self.assertIn(f"⚠ sl\\ash: wall: 2 {self.STRAY}", said(r))
        self.assertEqual((r.returncode, self.f.denies("sl\\ash")), (0, was))

    def test_what_is_saved_as_a_wall_comes_down_is_kept(self):
        mark = f"Edit(/{self.f.rules()})"
        path, real, saves = self.f.put(json.dumps({"permissions": {"deny": [mark]}, "env": OFF, **KEYS})), scope_wall.bare, []

        def bare(doc):
            if not saves:
                saves.append(1)
                path.write_text(json.dumps(saved))
            return real(doc)
        (self.f.proj / "node/.git/info/exclude").write_text(f"/{RULES}\n/{RULES}.tmp\n")
        for saved, want in (({"new": 1, "permissions": {"deny": [mark, "Read(//b)"]}, "env": OFF, **KEYS},
                             ("wrote", {"new": 1, "permissions": {"deny": ["Read(//b)"]}, "env": {}})),
                            ({"new": 2}, ("", {"new": 2}))):   # the save took the wall down itself
            saves.clear()
            path.write_text(json.dumps({"permissions": {"deny": [mark]}, "env": OFF, **KEYS}))
            with mock.patch.object(scope_wall, "bare", bare):
                did = scope_wall.strip(str(self.f.proj / "node"), False, lambda *a: self.fail("nothing to exclude"),
                                       str(self.f.proj))
            self.assertEqual((did[0], json.loads(path.read_text())), want)
            self.assertEqual(os.listdir(path.parent), [path.name])

    def test_an_open_repos_own_file_that_does_not_read_is_no_fault(self):
        for i, text in enumerate((b'{"permissions": {}} // mine', b'{"a": [1,]}', b"\xef\xbb\xbf{}", b"[1]", b'{"permissions": null}',
                                  b'{"permissions": {"deny": ["Edit(//typed)", "Edit(//else/.claude/settings.local.json)",]}}', None)):
            with self.subTest(text):
                self.f = Fixture(f"own-{i}")
                path = self.f.put("{}", "app")
                path.write_bytes(text) if text else path.chmod(0)
                for args in ((), ("--dry-run",), ("--from", str(self.f.proj / "app"))):
                    r = self.f.write(*args)
                    self.assertEqual((r.returncode, [ln for ln in said(r) if "app" in ln]), (0, []), r.stdout)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600 if text else 0)

    def test_a_persons_deny_on_another_rules_file_is_no_mark(self):
        path = self.f.put(json.dumps({"permissions": {"deny": [
            f"Edit(/{self.f.root}/me/{RULES})", "Edit(//typed)", f"Edit(/{self.f.proj}/node/{RULES})"]},
            "env": {"DISABLE_BUG_COMMAND": "1"}}), "app")
        was = path.read_bytes()
        for args in ((), ("--from", str(self.f.proj / "app"))):
            self.assertNotIn("app", "\n".join(said(self.f.write(*args))))
        self.assertEqual(path.read_bytes(), was)

    def test_a_mark_without_the_names_of_all_four_keys_takes_nothing_and_is_said(self):
        # one typed by hand in a repo no scope ever walled, for this checkout here or in another projects folder
        most = {k: v for k, v in OFF.items() if k != "DISABLE_BUG_COMMAND"}
        for i, (top, keys) in enumerate((("{proj}", {}), ("/before/projects", {}), ("{proj}", {"env": most, **KEYS}),
                                         ("{proj}", {"env": OFF}))):
            with self.subTest(i):
                self.f = Fixture(f"typed-{i}")
                path = self.f.put(json.dumps({"permissions": {"deny": [
                    f"Edit(/{top.format(proj=self.f.proj)}/app/{RULES})", "Edit(//typed)", "Read(//b)"]}, **keys}), "app")
                before = path.read_bytes(), path.stat().st_ino
                for args in ((), ("--dry-run",), ("--from", str(self.f.proj / "app"))):
                    r = self.f.write(*args)
                    self.assertEqual((r.returncode, [ln for ln in said(r) if "app" in ln]), (0, [
                        f"⚠ app/{RULES}: 2 Edit(//…) denies left, one of them the wall's mark, without the wall's four keys: "
                        "remove them by hand if they are a wall"]), r.stdout)
                self.assertEqual((path.read_bytes(), path.stat().st_ino), before)

    def test_a_checkout_renamed_as_it_left_the_scope_is_left_and_said(self):
        self.f.write()
        was = self.f.denies()
        (self.f.proj / "node").rename(self.f.proj / "renamed")
        del self.f.repos["node"]
        self.f.repos["renamed"] = {}
        self.f.scopes["sealed"].update(file="renamed/sealed.code-workspace", confidential=False,
                                       repos=["renamed", "group/node2"])
        r = self.f.write()
        self.assertIn(f"⚠ renamed: wall: 3 {self.STRAY}", said(r))
        self.assertEqual((r.returncode, self.f.denies("renamed")), (0, was))
        self.f.scopes["sealed"]["confidential"] = True   # renamed first, then opened: the write between marks it anew
        self.f.write()
        self.f.scopes["sealed"]["confidential"] = False
        self.f.write()
        self.assertEqual(self.f.denies("renamed"), [])

    def test_a_session_in_a_checkout_git_places_elsewhere_opens_its_own(self):
        # a member that is a link, one with its git dir elsewhere, a submodule, and one named by its whole path
        far = self.f.root / "real"
        self.f.git(self.f.root, "init", "-q", str(far))
        (self.f.proj / "link").symlink_to(far)
        self.f.git(self.f.root, "init", "-q", "--separate-git-dir", str(self.f.root / "side.git"), str(self.f.proj / "side"))
        self.f.git(self.f.proj / "app", "-c", "protocol.file.allow=always", "submodule", "add", "-q",
                   str(self.f.proj / "node"), "sub")
        whole = self.f.root / "whole"
        self.f.git(self.f.root, "init", "-q", str(whole))
        keys = ["link", "side", "app/sub", str(whole)]
        self.f.repos.update({k: {} for k in keys})
        self.f.scopes["sealed"]["repos"] += keys
        self.f.write()
        for key in keys:
            self.f.hand_over(key)
        for key in keys:
            self.assertNotEqual(self.f.denies(key), [], key)
            (self.f.proj / key / "deep").mkdir()
            r = self.f.write("--from", str(self.f.proj / key / "deep"))
            self.assertEqual((self.f.denies(key), r.stdout.count("taken down")), ([], 1), r.stdout)

    def test_a_number_json_has_not_is_a_fault_in_a_current_wall_too(self):
        self.f.write()
        current = self.f.rules().read_text()
        for word in ("NaN", "-Infinity"):
            text = current.replace("{", f'{{"a": {word},', 1)
            self.f.rules().write_text(text)
            for args in (("--dry-run",), ()):
                r = self.f.write(*args)
                self.assertEqual((r.returncode, said(r)[-1 if not args else 0]), (
                    1, "✗ node: wall not written: its rules file is no JSON of a shape Claude Code reads"), r.stdout)
            self.assertEqual(self.f.rules().read_text(), text)

    # the scope's own list of paths (S5)

    def far(self, *names) -> Path:
        """A folder outside the projects folder, with NAMES made in it."""
        for name in names:
            (self.f.root / "far" / name).mkdir(parents=True)
        return self.f.root / "far"

    def test_the_scopes_list_shuts_its_paths_to_every_member(self):
        far = self.far("vault", "open", "real")
        (far / "one.md").write_text("x\n")
        (far / "lnk").symlink_to(far / "real")
        self.f.list(f"# a comment\n\n{far}/vault/\n  # another\n{far}/one.md\n{far}/lnk\n{far}/./vault", mode=0o644)
        before = tree(self.f.proj)
        dry = self.f.write("--dry-run")
        self.assertEqual({k: v for k, v in tree(self.f.proj).items() if "layer" not in k},
                         {k: v for k, v in before.items() if "layer" not in k}, "a dry run makes nothing")
        r = self.f.write("--from", str(self.f.proj / "node"))
        self.assertEqual(r.returncode, 0, r.stdout)
        want = [f"set node/{LIST} to mode 0600", f"wrote node/{RULES}: 6 rules", f"wrote group/node2/{RULES}: 6 rules"]
        self.assertEqual([ln for ln in r.stdout.splitlines() if ln in want], want)
        self.assertEqual([ln.replace("would write", "wrote").replace("would set", "set") for ln in dry.stdout.splitlines()
                          if "node" in ln and "code-workspace" not in ln], want)
        for key in ("node", "group/node2"):
            deny = self.f.denies(key)
            self.assertEqual([refused(deny, far / n) for n in ("vault/a", "one.md", "real/a", "lnk/a", "open/a", "one.mdx")],
                             [True, True, True, True, False, False])
            self.assertEqual(deny[-1], f"Edit(/{self.f.rules(key)})")
            self.assertEqual(self.f.status(key).replace("?? sealed.code-workspace\n", ""), "")
        self.assertEqual(stat.S_IMODE((self.f.proj / "node" / LIST).stat().st_mode), 0o600)
        self.assertNotIn("far", r.stdout.replace(str(self.f.root), ""))
        before = tree(self.f.proj)
        self.assertEqual(self.f.write("--from", str(self.f.proj / "node")).stdout, "✓ 2 scope files current\n")
        self.assertEqual(tree(self.f.proj), before)

    def test_a_listed_path_that_touches_the_scopes_own_is_skipped(self):
        far = self.far("trees", "near", "vault")
        for rel in ("far/trees/mine", "far/open"):
            self.f.git(self.f.proj / "node", "worktree", "add", "-q", "--detach", str(self.f.root / rel))
        shutil.rmtree(self.f.root / "far/open")   # a record whose folder is gone is no own path
        (far / "up").symlink_to(self.f.proj)
        self.f.dir("transcripts/node")
        self.f.write()
        was, proj = self.f.denies(), self.f.proj
        lines = ["/", proj, proj.parent, proj / "group", proj / "GROUP", far / "up", proj / "node", proj / "Node/src",
                 proj / "transcripts", proj / "transcripts/node2", far / "trees", far / "trees/mine/src", f"{far}//trees/"]
        self.f.list("\n".join(map(str, [*lines, far / "open", far / "vault"])))
        r = self.f.write()
        self.assertIn(f"⚠ node/{LIST}: lines {', '.join(str(n + 1) for n in range(len(lines)))} skipped: each is, holds or "
                      "lies in a folder of the scope's own", r.stdout.splitlines())
        self.assertEqual(self.f.denies(), [*was[:-1], f"Edit(/{far}/open)", f"Edit(/{far}/vault)", was[-1]])
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_worktree_no_line_meets_costs_no_wall_when_it_does_not_read(self):
        far = self.far("vault", "trees")
        self.f.git(self.f.proj / "node", "worktree", "add", "-q", "--detach", str(far / "trees/mine"))
        at = far / "trees/mine/.git"
        at.unlink()
        at.symlink_to(at)
        self.f.list(f"{far}/vault\n")
        self.assertEqual(self.f.write().returncode, 0)
        was = self.f.denies()
        self.assertIn(f"Edit(/{far}/vault)", was)
        self.f.list(f"{far}/trees\n")
        r = self.f.write()
        self.assertEqual((r.returncode, r.stdout.count("✗"), self.f.denies()), (1, 1, was), r.stdout)

    def test_a_bad_line_leaves_the_rest_of_the_wall(self):
        far = self.far("vault")
        self.f.list("\n".join([str(far / "vault"), "notes/relative", f"{far}/st*r", "~", f"{far}/end ", f"{far}/up/../vault"]).encode()
                    + f"\n{far}/caf".encode() + b"\xe9\n" + f"{far}/later\n".encode())
        for _ in range(2):   # said by each run while it stands: sync.py says it once
            r = self.f.write()
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertEqual([ln for ln in r.stdout.splitlines() if LIST in ln], [
                f"⚠ node/{LIST}: lines 2, 3, 4, 5, 6, 7 skipped: no absolute path a rule can spell",
                f"⚠ node/{LIST}: line 8: nothing is there; its rule stands"])
            for word in ("relative", "st*r", "later", "vault"):
                self.assertNotIn(word, r.stdout)
            for key in ("node", "group/node2"):
                self.assertEqual(self.f.denies(key)[-3:-1], [f"Edit(/{far}/vault)", f"Edit(/{far}/later)"])

    def test_a_list_that_does_not_read_leaves_the_scopes_files(self):
        def link(path, to):
            path.unlink() if path.is_file() else shutil.rmtree(path)
            path.symlink_to(to)
        for i, (make, why) in enumerate((
                (lambda f, p: p.chmod(0), "PermissionError"),
                (lambda f, p: link(p, f.list("/srv/theirs", "third")), "it is a link or no plain file"),
                (lambda f, p: (p.unlink(), p.mkdir()), "it is a link or no plain file"),
                (lambda f, p: link(p.parent, f.list("/srv/theirs", "third").parent), "its folder is a link"),
                (lambda f, p: link(p.parent, f.root / "none"), "its folder is a link"),
                (lambda f, p: (shutil.rmtree(p.parent), p.parent.write_text("x")), "NotADirectoryError"))):
            with self.subTest(i):
                if why == "PermissionError" and not os.getuid():
                    self.skipTest("root reads it")
                self.f = Fixture(f"unread-{i}")
                self.f.third()
                path = self.f.list("/srv/far\n")
                self.f.write()
                before = [tree(self.f.proj / k / ".claude") for k in ("node", "group/node2")]
                make(self.f, path)
                self.f.dir("newcomer")
                for args in (("--dry-run",), ()):
                    r = self.f.write(*args)
                    self.assertEqual(r.returncode, 1, r.stdout)
                    self.assertEqual([ln for ln in r.stdout.splitlines() if "✗" in ln], [
                        f"✗ node/{LIST} does not read ({why}): the scope's rules files are left as they were"], r.stdout)
                self.assertEqual([tree(self.f.proj / k / ".claude") for k in ("node", "group/node2")], before)
                self.assertIn(f"Edit(/{self.f.proj}/newcomer)", self.f.denies("third"))

    def test_a_list_git_still_sees_is_its_own_checkouts_fault(self):
        for i, (make, why) in enumerate((
                (lambda f: f.git(f.proj / "node", "add", "-f", LIST), "its edit-deny list is tracked in git"),
                (lambda f: (f.proj / "node/.gitignore").write_text(f"!{LIST}\n"), "a .gitignore un-ignores its edit-deny list"))):
            with self.subTest(why):
                self.f = Fixture(f"seen-{i}")
                self.f.list("/srv/far\n")
                make(self.f)
                for args in (("--dry-run",), ()):
                    r = self.f.write(*args)
                    self.assertEqual([ln for ln in r.stdout.splitlines() if "✗" in ln], [f"✗ node: wall not written: {why}"])
                self.assertFalse(self.f.rules().exists())
                self.assertIn("Edit(//srv/far)", self.f.denies("group/node2"))

    def test_one_scopes_list_never_reaches_another_scope(self):
        self.f.third()
        self.f.list("/srv/far\n")
        self.f.list("/srv/theirs\n", "app")   # an open repo's is nobody's
        self.f.write()
        for key, want in (("node", True), ("group/node2", True), ("third", False)):
            self.assertIs("Edit(//srv/far)" in self.f.denies(key), want, key)
            self.assertNotIn("Edit(//srv/theirs)", self.f.denies(key))
        self.f.hand_over("group/node2", "next")
        self.f.list("/srv/next\n", "third")
        self.f.write()
        self.assertEqual([r for r in self.f.denies("group/node2") if "//srv" in r], ["Edit(//srv/next)"])
        # a window's file may still name an anchor that is another scope's now: its list is that scope's
        path = self.f.proj / "third/next.code-workspace"
        path.write_text(json.dumps({"folders": [{"path": "../node"}]}))
        self.assertNotIn("srv/far", self.f.write("--dry-run").stdout)
        repos, scopes = self.f.repos, self.f.scopes
        code = ("import json, sys; sys.path.insert(0, sys.argv[3]); import common\n"
                "repos, sc, base = json.loads(sys.argv[2])\n"
                "print(common.load_source('s', sys.argv[1]).anchor_key(sc, repos, base))")
        for text, want in ((path.read_text(), "third"), ('{"folders": {"a": 1}}', "third"),
                           ('{"folders": [{"path": "../group/node2"}]}', "group/node2")):
            path.write_text(text)
            out = subprocess.run([sys.executable, "-B", "-W", "ignore", "-c", code, str(MOD / "bin/scopes"),
                                  json.dumps([repos, scopes["next"], str(self.f.proj)]), str(MOD.parent / "regatta/hooks")],
                                 stdin=subprocess.DEVNULL, text=True, stdout=subprocess.PIPE, timeout=60, env={**ENV, "REGATTA_CONFIG": str(self.f.root / "cfg")})
            self.assertEqual(out.stdout.strip(), want)

    def test_a_removed_lines_rule_goes_and_is_not_called_typed(self):
        path, gone = self.f.list("/srv/far\n/srv/near\n"), "Edit(//…) denies outside the projects folder taken out"
        self.f.write()
        path.write_text("/srv/near\n")
        r = self.f.write()
        for key in ("node", "group/node2"):
            self.assertEqual([ln for ln in said(r) if f"⚠ {key}:" in ln],
                             [f"⚠ {key}: wall: 1 {gone}: no line of node/{LIST} gives them"])
            self.assertEqual([d for d in self.f.denies(key) if "//srv" in d], ["Edit(//srv/near)"])
        path.unlink()
        for args in (("--dry-run",), ()):
            r = self.f.write(*args)
            self.assertEqual([ln for ln in said(r) if "⚠" in ln], [
                f"⚠ {key}: wall: 1 {gone}: no line of node/{LIST} gives them" for key in ("node", "group/node2")])
        self.assertEqual(self.f.denies(), self.f.deny())
        self.assertEqual(said(self.f.write()), [])

    def test_a_removed_line_is_not_called_typed_where_no_rule_marks_the_wall(self):
        self.f.repos["sl\\ash"] = {}
        self.f.git(self.f.root, "init", "-q", str(self.f.dir("sl\\ash")))
        self.f.scopes["sealed"]["repos"].append("sl\\ash")
        path = self.f.list("/srv/far\n")
        self.f.write()
        self.f.dir("newcomer")
        self.assertNotIn("did not write", self.f.write().stdout)
        path.unlink()
        self.assertIn(f"⚠ sl\\ash: wall: 1 Edit(//…) denies outside the projects folder taken out: no line of node/{LIST} "
                      "gives them", said(self.f.write()))

    def patched(self, code: str) -> dict:
        """The environment in which every Python the run starts first runs CODE. A stand-in for an `os` function there is an
        object: Python 3.9's pathlib would bind a function as a method."""
        (self.f.root / "site").mkdir(exist_ok=True)
        (self.f.root / "site/sitecustomize.py").write_text(code)
        return {"PYTHONPATH": str(self.f.root / "site")}

    def test_a_mode_that_is_not_set_costs_no_wall(self):
        env = self.patched("import os\nreal = os.chmod\nclass Chmod:\n  def __call__(self, path, *a, **k):\n"
                           "    if str(path).endswith('edit-deny'):\n        raise PermissionError(1, 'no', path)\n"
                           "    return real(path, *a, **k)\nos.chmod = Chmod()\n")
        self.f.list("/srv/far\n", mode=0o644)
        for args in (("--dry-run",), (), ()):
            r = self.f.write(*args, **env)
            self.assertEqual((r.returncode, [ln for ln in r.stdout.splitlines() if LIST in ln and "line" not in ln]), (0, [
                f"⚠ node/{LIST}: its mode could not be set to 0600 (PermissionError)"]), r.stdout)
        self.assertIn("Edit(//srv/far)", self.f.denies("group/node2"))

    def test_a_listed_path_that_does_not_answer_keeps_its_rule_and_holds_nothing(self):
        far = self.far("vault", "real")
        (far / "lnk").symlink_to(far / "real")
        self.f.list(f"{far}/hung//share/\n{far}/lnk\n{far}/vault\n{self.f.proj}\n")
        env = self.patched("import os, time\nreal = os.lstat\nclass Lstat:\n  def __call__(self, path, *a, **k):\n"
                           "    if '/hung' in os.fsdecode(path):\n        time.sleep(300)\n"
                           "    return real(path, *a, **k)\nos.lstat = Lstat()\n")
        for args in (("--dry-run",), ()):
            start = time.monotonic()
            r = self.f.write(*args, **env)
            self.assertLess(time.monotonic() - start, 60)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertEqual([ln for ln in r.stdout.splitlines() if "⚠" in ln], [
                f"⚠ node/{LIST}: line 4 skipped: each is, holds or lies in a folder of the scope's own",
                f"⚠ node/{LIST}: line 1: no answer from there; its rule stands as spelt"])
        self.assertEqual(self.f.denies()[-4:-1], [f"Edit(/{far}/{n})" for n in ("hung/share", "real", "vault")])

    def test_a_look_that_cannot_be_killed_is_left_behind(self):
        seen = []

        class Stuck(subprocess.Popen):   # asleep in the kernel: a kill does nothing, and a wait would never end
            def kill(self):
                seen.append(self)

            def wait(self, timeout=None):
                raise AssertionError("waited for it")
        with mock.patch.object(scope_wall, "LOOK_WAIT", 1), mock.patch.object(scope_wall.subprocess, "Popen", Stuck), \
                mock.patch.object(scope_wall, "LOOK", "import time; time.sleep(300)"):
            start = time.monotonic()
            self.assertEqual(scope_wall.look({3: "/srv/far"}), {})
            self.assertLess(time.monotonic() - start, 30)
        self.assertEqual(len(seen), 1)
        self.assertIsNone(seen[0].poll(), "still running")
        subprocess.Popen.kill(seen[0])
        subprocess.Popen.wait(seen[0])

    def test_a_list_in_another_member_is_said_not_used(self):
        self.f.list("/srv/far\n")
        self.f.list("/srv/near\n", "group/node2")
        for args in (("--dry-run",), (), ()):
            r = self.f.write(*args)
            self.assertEqual([ln for ln in r.stdout.splitlines() if "group/node2/.regatta" in ln], [
                f"⚠ group/node2/{LIST} is not used: the scope's list is node/{LIST}"], r.stdout)
        self.assertNotIn("Edit(//srv/near)", self.f.denies("group/node2"))
        (self.f.proj / "node" / LIST).unlink()   # none in the anchor: more reason to say it
        self.assertIn(f"⚠ group/node2/{LIST} is not used", self.f.write().stdout)

    def test_the_home_of_a_line_is_the_logins_not_the_environments(self):
        import pwd
        login = pwd.getpwuid(os.getuid())
        home = self.far("home/clients") / "home"
        args = self.f.scopes["sealed"], self.f.repos, str(self.f.proj)
        with mock.patch.object(pwd, "getpwuid", lambda uid: mock.Mock(pw_dir=str(home))), \
                mock.patch.dict(os.environ, {"HOME": "/elsewhere"}):
            got = scope_wall.listed(*args, b"%s/clients\n%s/none\n%s\n" % (b"~", b"~", b"~"))
            self.assertEqual(got.deny, [f"Edit(/{home}/clients)", f"Edit(/{home}/none)"])
            self.assertEqual((got.bad, got.own, got.gone), ([3], [], [2]))
        with mock.patch.object(pwd, "getpwuid", mock.Mock(side_effect=KeyError("uid"))):   # a container's bare uid
            self.assertEqual(scope_wall.listed(*args, b"~" + b"/a\n/b").bad, [1])
        self.assertEqual(pwd.getpwuid(os.getuid()), login)

    # the keys beside the wall (S6)

    def test_the_four_keys_stand_beside_the_wall_and_an_open_repo_gets_none(self):
        self.f.put('{"env": {"A": "1", "DISABLE_ERROR_REPORTING": "1"}}')
        self.assertEqual(said(self.f.write()), [f"wrote node/{RULES}: 3 rules", f"wrote group/node2/{RULES}: 3 rules"])
        for key, own in (("node", {"A": "1"}), ("group/node2", {})):
            text = self.f.rules(key).read_text()
            self.assertEqual(json.dumps(json.loads(text), sort_keys=True), json.dumps(
                {"permissions": {"deny": self.f.deny(key)}, "env": {**own, **OFF}, **KEYS}, sort_keys=True))
        for key in ("app", "layer"):
            self.assertFalse(self.f.rules(key).exists())
        self.assertEqual(self.f.write().stdout, "✓ 2 scope files current\n")
        doc = json.loads(self.f.rules().read_text())
        del doc["env"]["DISABLE_BUG_COMMAND"]   # one that goes missing is put back
        self.f.rules().write_text(json.dumps(doc))
        self.f.write()
        self.assertEqual(json.loads(self.f.rules().read_text())["env"], {"A": "1", **OFF})

    def test_a_key_set_otherwise_is_left_and_named_and_only_our_values_are_taken_back(self):
        # 1 is not "1": a value that is only like ours is a person's; and two keys the wall leaves alone (R13)
        mine = {"remoteControlAtStartup": True, "crossSessionInbound": "refuse",
                "env": {"DISABLE_BUG_COMMAND": "hold-xyz", "DISABLE_ERROR_REPORTING": 1, "DISABLE_TELEMETRY": "1", "A": "1"}}
        self.f.put(json.dumps(mine))
        left = ("⚠ node: left as set, not as the wall sets it: remoteControlAtStartup, env DISABLE_ERROR_REPORTING, "
                "env DISABLE_BUG_COMMAND")
        for args in (("--dry-run",), (), ()):   # said by each run while it stands: sync.py says it once
            r = self.f.write(*args)
            self.assertEqual((r.returncode, [ln for ln in r.stdout.splitlines() if "⚠" in ln]), (0, [left]), r.stdout)
            self.assertNotIn("hold-xyz", r.stdout)
        self.assertEqual(json.dumps(json.loads(self.f.rules().read_text()), sort_keys=True), json.dumps(
            {**mine, "env": {**OFF, **mine["env"]}, "permissions": {"deny": self.f.deny()}}, sort_keys=True))
        self.f.scopes["sealed"]["confidential"] = False
        self.assertNotIn("left as set", self.f.write().stdout)
        for key, want in (("node", mine), ("group/node2", {"env": {}})):
            self.assertEqual(json.dumps(json.loads(self.f.rules(key).read_text()), sort_keys=True),
                             json.dumps({**want, "permissions": {"deny": []}}, sort_keys=True))

    def test_our_values_in_a_file_no_wall_was_in_are_a_persons(self):
        path = self.f.put(json.dumps({"env": OFF, **KEYS}), "app")
        was = path.read_bytes()
        self.f.write()
        self.assertEqual(path.read_bytes(), was)


if __name__ == "__main__":
    unittest.main()
